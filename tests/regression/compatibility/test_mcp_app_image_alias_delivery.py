# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""App aliases consume the same actually delivered image; fixed Windows keep theirs."""

import asyncio
import base64
import gc
import random
import unittest
import weakref
from contextlib import nullcontext
from contextvars import copy_context
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from computer_use import VisualRef
from computer_use.client.computer import App, computer_for_controller
from computer_use.client.execution import ExecutionCancellation, execution_scope
from computer_use.client.factory import session_controller
from computer_use.client.host import (
    set_action_handler,
    set_diagnostic_handler,
    set_execution_guard,
    set_observation_handler,
    set_preview_handler,
    set_text_page_handler,
)
from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.requests import ObserveUI, ResolveElement, UIPointer
from computer_use.interaction.agent.scope import window_scope
from computer_use.interaction.query.instances.scope import adopt, display_selection
from computer_use.interaction.read.acquisition.components.support import ObservationGap
from computer_use.interaction.read.acquisition.images.capture import WindowImage
from computer_use.interaction.read.acquisition.images.composite.pipeline import InterfaceImagePipeline
from computer_use.interaction.read.views.collection import CollectionPlan
from computer_use.interaction.read.views.publication import publish
from computer_use.interaction.read.views.window_parts import WindowPart
from computer_use.interaction.requests import ComputerInput
from computer_use.interaction.write.request.model import ActionPlan
from computer_use.interaction.write.request.pipeline import ExecuteNativeWrite
from computer_use.interaction.write.ui.pipeline import InterfacePointerPipeline
from computer_use.json import dumps, utf8
from computer_use.native.contracts import Binding, HostPolicy
from computer_use.native.scopes import RunningApplication
from computer_use.native.transport import ConnectionPort
from computer_use.pipeline.core import Control
from computer_use.protocol.captures import capture_metadata, decode_capture
from computer_use.protocol.execution import decode_capture_request
from computer_use.session import images as images_state
from computer_use.session.events import action_completed, explicit_observation_completed
from computer_use.session.images import register_image_delivery
from computer_use.session.interfaces import ApplicationEntry, WindowIdentity
from computer_use.session.observation_data import observation_data
from computer_use.session.operations import OperationBudget
from computer_use.session.state import AppState
from computer_use.session.windows import WindowReferences
from computer_use_mcp.image_delivery import prepare_image
from computer_use_mcp.output import OutputBuffer
from computer_use_mcp.runtime import Runtime
from PIL import Image, ImageChops

from regression.compatibility.global_input_fixtures import PrimitiveConnection


def surface(key, *, scope=None, parent=None, accessible=True, parent_state=None):
    return {
        "window": key,
        "instance": f"owner:{scope or key}",
        "surface": f"surface:{scope or key}",
        "node": f"node:{key}" if accessible else None,
        "title": "same title",
        "kind": "window",
        "parent": parent,
        "parentState": parent_state or ("known" if parent else "none"),
        "modal": False,
        "nativeWindow": True,
        "accessibility": accessible,
    }


def directory(*items, focus="a", partial=False, application="editor", ended=()):
    return {
        "kind": "surfaces",
        "session": "session",
        "platform": "macos",
        "application": application,
        "observed": {"id": "directory", "startedAt": 1, "completedAt": 2},
        "surfaces": list(items),
        "focusedWindow": focus,
        "stopReasons": ["incomplete"] if partial else [],
        "rootDiscoveryComplete": not partial,
        "endedWindows": [{key: item[key] for key in ("window", "instance", "surface")} for item in ended],
        "provider": {"status": "alreadyEnabled", "attribute": None, "writeStatus": None},
    }


def setup(*items):
    port = SimpleNamespace(
        connection=SimpleNamespace(
            session="session", platform="macos", capabilities=(), session_identity=(1, "session")
        ),
        calls=SimpleNamespace(retired=False),
    )
    controller = session_controller(port)
    app = App(
        controller,
        {
            "selector": "editor",
            "_nativeState": AppState("editor", running=RunningApplication("editor", "Editor", "session")),
        },
        _internal=True,
    )
    facts = directory(*(items or (surface("a"), surface("b"))))
    adopt(controller, app, facts)
    app._instance.anchor = display_selection(controller, app._instance, facts)
    return controller, app


def ref(app, key):
    return next(number for number, window in app._instance.windows.items() if window == key)


class AppImageAliasDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.previous_delivery = images_state._delivery_required
        self.events = []
        self.runtime = Runtime(self.events.append)
        with execution_scope(self.runtime.executor):
            self.controller, self.app = setup()
            self.window = window_scope(self.controller, self.app, ref(self.app, "a"))
        self.alias = App(self.controller, {"selector": "editor"}, _internal=True)
        adopt(self.controller, self.alias, self.app._instance.directory)
        self.assertIsNot(self.alias, self.app)
        self.assertIs(self.alias._instance, self.app._instance)
        self.captures = []
        self.write = SimpleNamespace(arun=AsyncMock(return_value="dispatched"))
        self.pointer = InterfacePointerPipeline(self.controller, self.write)
        self.runtime.task_namespace.update(
            app=self.app,
            computer=computer_for_controller(self.controller),
            compose=lambda *args: self.runtime.executor.call(self.compose, *args),
            alias=self.alias,
            window=self.window,
            scope=lambda ref: self.runtime.executor.call(window_scope, self.controller, self.app, ref),
            observe=lambda *args: self.runtime.executor.call(self.observe, *args),
            capture=lambda *args: self.runtime.executor.call(self.capture, *args),
            click=lambda ui, point=(20, 30): self.runtime.executor.run(lambda: self.click(ui, point)),
            publish_text=lambda ui: self.runtime.executor.call(publish, self.controller, ui, "Text only", None),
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

    def capture(
        self, ui, key, size=(100, 80), color=None, origin=(0, 0), mark=None, visual=None, *, noise_seed=None, **facts,
    ):
        item = ui._instance.members[key]
        identity = "capture-" + str(len(self.captures))
        buffer = BytesIO()
        with Image.new("RGB", size, color or ("white" if key == "a" else "black")) as pixels:
            if noise_seed is not None:
                pixels.frombytes(random.Random(noise_seed).randbytes(3 * size[0] * size[1]))
            if mark is not None:
                x, y, fill = mark
                pixels.paste(fill, (x - 5, y - 5, x + 6, y + 6))
            pixels.save(buffer, format="PNG")
        target = Binding("session", item["instance"], key, item["surface"], capture=identity)
        png = decode_capture(
            {
                "id": identity,
                **facts,
                **({"visualText": visual} if visual else {}),
                "kind": "window",
                "scope": target.surface,
                "startedAt": 1,
                "completedAt": 2,
                "width": size[0],
                "height": size[1],
                "png": base64.b64encode(buffer.getvalue()).decode(),
            },
            "window",
        )
        part = WindowPart(
            target,
            image=WindowImage(target, png, {}, {"nativeSpace": "screen", "toNative": (1, 0, 0, 1, *origin)}),
        )
        image, _ = InterfaceImagePipeline(self.controller).run(ui, [part])
        ui._image, ui._context = image, key
        self.captures.append(image)
        return image

    def observe(self, ui, key, presentations=(), gaps=(), color=None):
        image = self.capture(ui, key, color=color)
        text = "Observed " + key + "\n" + "\n".join(gap.detail for gap in gaps)
        return publish(self.controller, ui, text, image.png, presentations=presentations, partial=bool(gaps), gaps=gaps)

    def source_part(self, key, token, color, *, visual=None, size=(100, 80), opaque=None):
        item = self.app._instance.members[key]
        target = Binding("session", item["instance"], key, item["surface"], capture=token)
        buffer = BytesIO()
        with Image.new("RGBA" if isinstance(color, tuple) else "RGB", size, color) as pixels:
            if opaque is not None:
                pixels.paste("white", opaque)
            pixels.save(buffer, format="PNG")
        png = decode_capture(
            {
                "id": token,
                **({"visualText": visual} if visual else {}),
                "kind": "window",
                "scope": target.surface,
                "startedAt": 1,
                "completedAt": 2,
                "width": size[0],
                "height": size[1],
                "png": base64.b64encode(buffer.getvalue()).decode(),
            },
            "window",
        )
        return WindowPart(
            target,
            image=WindowImage(
                target,
                png,
                {},
                {"nativeSpace": "screen", "toNative": (1, 0, 0, 1, 0, 0)},
            ),
        )

    def compose(self, ui, keys, presentations=()):
        parts = []
        for index, key in enumerate(keys):
            image = self.capture(ui, key)
            original = image.pieces[0].image
            image = replace(original, coordinates={"nativeSpace": "screen", "toNative": (1, 0, 0, 1, index * 120, 0)})
            parts.append(WindowPart(original.target, image=image))
        self.composition_gaps = []
        canvas, _ = InterfaceImagePipeline(self.controller).run(ui, parts, on_gap=self.composition_gaps.append)
        ui._image = canvas
        self.captures.append(canvas)
        plan = CollectionPlan(keys[0], "image")
        plan.order = tuple(WindowIdentity.of(ui._instance.members[key]) for key in keys)
        for key, part in zip(keys, parts):
            identity = WindowIdentity.of(ui._instance.members[key])
            plan.requested[identity] = frozenset(("image",))
            plan.captured(ui._instance.members[key], part)
        coverage = plan.coverage(ui._instance.directory, parts, tuple(piece.window for piece in canvas.pieces))
        return publish(
            self.controller,
            ui,
            "Composite",
            canvas.png,
            partial=bool(self.composition_gaps),
            window_coverage=coverage,
            presentations=presentations,
        )

    async def click(self, ui, point=(20, 30)):
        # Exercise actual image selection/mapping and dispatch target, without UI input.
        with patch(
            "computer_use.interaction.write.ui.pipeline.refresh_input_scope",
            AsyncMock(return_value=ui._instance.directory),
        ):
            return await self.pointer.run(ui, "click", (point,), {}, None)

    async def execute(self, code, *, reset_images=False):
        if reset_images:
            self.runtime.executor.call(images_state.reset_image_delivery)
        result = await self.runtime.execute(
            {
                "code": code,
                "executionId": len(self.events) + 1,
            }
        )
        self.assertFalse(result.get("isError"), result)
        return result

    def last_target(self):
        return self.write.arun.call_args.args[0].target

    async def visual_pointer(self, request):
        with patch(
            "computer_use.interaction.write.ui.pipeline.refresh_input_scope",
            AsyncMock(return_value=request.owner._instance.directory),
        ):
            return await self.pointer.run(
                request.owner, request.intent, request.points, request.options, None,
                global_input=request.global_input, image=request.image,
            )

    async def assert_saved_visual_unavailable(self):
        with patch.object(self.controller, "run", new=self.visual_pointer):
            result = await self.runtime.execute({"executionId": len(self.events) + 1, "code": "app.click(at=saved)"})
        self.assertTrue(result.get("isError"))
        self.assertIn("not been delivered", result["content"][-1]["text"])

    async def visual_publication(
        self, suffix="", *, size=(100, 80), visual="always", labels=("Freight",), fixed=False, omit_image=False,
        cancellation=None,
    ):
        reads = []
        run = self.controller.run

        async def read(request):
            if isinstance(request, ComputerInput):
                return await run(request)
            if isinstance(request, ResolveElement):
                raise local_failure("No named AX control", "element_not_found")
            if isinstance(request, UIPointer):
                return await self.visual_pointer(request)
            reads.append(request.view)
            if request.view == "tree":
                return publish(self.controller, self.app, "Tree: unavailable", None)
            evidence = {
                "source": "macOSVision",
                "status": "complete",
                "truncated": False,
                "language": "en",
                "lines": [{
                    "text": labels[min(len(reads) - 1, len(labels) - 1)],
                    "rect": {"x": size[0] * 0.3, "y": size[1] * 0.3, "width": size[0] * 0.4, "height": size[1] * 0.4},
                }],
            }
            ui = self.window if request.window is not None else self.app
            image = self.capture(ui, "a", size=size, visual=evidence)
            return publish(
                self.controller, ui, "Tree: unavailable", image.png, on_observation=explicit_observation_completed,
            )

        with (
            patch.object(self.controller, "run", new=read),
            patch.object(App, "_visual_text_supported", return_value=True),
        ):
            scope = ref(self.app, "a") if fixed else None
            code = f'o = app.read(view="both", visual="{visual}", window={scope})\n' + suffix
            if omit_image:
                with patch.object(OutputBuffer, "TEXT_LIMIT", 1):
                    result = await self.runtime.execute(
                        {"executionId": len(self.events) + 1, "code": code}, cancellation=cancellation,
                    )
            else:
                result = await self.execute(code)
        texts = "\n".join(b["text"] for b in result["content"] if b["type"] == "text")
        images = [base64.b64decode(b["data"]) for b in result["content"] if b["type"] == "image"]
        return self.runtime.task_namespace["o"], texts, images

    async def test_stored_visual_observation_keeps_marked_image_legend_and_input_map(self):
        from computer_use.visual import render

        with patch.object(render, "_render_marked", wraps=render._render_marked) as draw:
            observed, text, images = await self.visual_publication(size=(2500, 1000))
        self.assertEqual(draw.call_count, 1)
        self.assertIsNotNone(observation_data(observed))
        self.assertIn('v1 "Freight"', observed.text)
        self.assertIs(observed.source_screenshot, self.captures[-1].png)
        self.assertEqual(text.count('v1 "Freight"'), 1)
        self.assertEqual(images, [bytes(observed.screenshot)])
        self.assertNotEqual(images[0], bytes(observed.source_screenshot))
        with Image.open(BytesIO(images[0])) as image:
            self.assertEqual(image.size, (2048, 831))
            self.assertEqual(image.getpixel((595, 400))[:3], (255, 47, 179))
        await self.execute("click(app, (1024, 409))")
        self.assertEqual(self.last_target().capture, observed.visual.frame_id)

    async def test_same_marks_reuse_only_pixels_and_deliver_the_latest_frame_and_legend(self):
        from computer_use.visual import render

        with patch.object(render, "_render_marked", wraps=render._render_marked) as draw:
            first, _, left = await self.visual_publication(labels=("Previous",), size=(2500, 1000))
            second, text, right = await self.visual_publication(labels=("Current",), size=(2500, 1000))
        self.assertEqual(left, right)
        self.assertIsNot(first.screenshot, second.screenshot)
        self.assertIsNot(first.source_screenshot, second.source_screenshot)
        self.assertNotEqual(first.visual.frame_id, second.visual.frame_id)
        self.assertIn('v1 "Current"', text)
        self.assertNotIn("Previous", text)
        await self.execute("click(app, (1024, 409))")
        self.assertEqual(self.last_target().capture, second.visual.frame_id)
        self.assertEqual(draw.call_count, 1)

    async def test_reuse_cannot_make_a_display_failure_lose_the_observation(self):
        from computer_use.visual import render

        # Measuring the layout used to happen only inside render_marks().
        with patch.object(render, "_unmarked_regions", side_effect=ValueError("cannot place badge")):
            observed, text, images = await self.visual_publication()
        self.assertIs(observed.source_screenshot, self.captures[-1].png)
        self.assertEqual(images, [prepare_image(observed.source_screenshot).png])
        self.assertIn('v1 "Freight"', text)

    async def test_digest_failure_preserves_the_freshly_drawn_badges(self):
        from computer_use.visual import render

        digest = render.sha256
        source = None

        def fail_on_copy(png):
            if png is not self.captures[-1].png:
                raise MemoryError
            return digest(png)

        for failure in [MemoryError, fail_on_copy]:
            with patch.object(render, "sha256", side_effect=failure):
                observed, text, images = await self.visual_publication()
            self.assertIsNot(source, observed.source_screenshot)
            source = observed.source_screenshot
            self.assertNotEqual(images, [bytes(source)])
            self.assertEqual(images, [bytes(observed.screenshot)])
            self.assertIn('v1 "Freight"', text)

    async def test_edited_badges_or_changed_source_require_fresh_pixels(self):
        from computer_use.visual import render

        with patch.object(render, "_render_marked", wraps=render._render_marked) as draw:
            prior, _, expected = await self.visual_publication()
            prior.screenshot[-1] ^= 1
            full, _, result = await self.visual_publication()
            self.assertEqual(result, expected)
            self.assertEqual(draw.call_count, 2)
            original = self.capture

            def colored(*args, **kwargs):
                return original(*args, color="mistyrose", **kwargs)

            with patch.object(self, "capture", new=colored):
                changed, _, _ = await self.visual_publication()
            self.assertNotEqual(full.screenshot, changed.screenshot)
            self.assertEqual(draw.call_count, 3)

    async def test_moved_number_or_unmarked_ocr_text_changes_the_badge_layout(self):
        from computer_use.visual.index import build_visual_index

        def one_number(*args, **kwargs):
            index = build_visual_index(*args, **kwargs)
            return replace(index, elements=index.elements[:1])

        original = self.capture

        def modified(*args, visual, **kwargs):
            if protected:
                visual["lines"].append({
                    "text": "AX", "rect": {"x": 30, "y": 7, "width": 50, "height": 14},
                })
            visual["lines"][0]["rect"]["x"] = left
            return original(*args, visual=visual, **kwargs)

        with patch.object(self, "capture", new=modified), patch(
            "computer_use.client.computer.build_visual_index", side_effect=one_number
        ):
            left, protected = 30, False
            original_view, _, _ = await self.visual_publication()
            protected = True
            protected_view, _, _ = await self.visual_publication()
            left = 47
            moved, _, _ = await self.visual_publication()
        self.assertEqual(original_view.source_screenshot, moved.source_screenshot)
        self.assertNotEqual(original_view.screenshot, protected_view.screenshot)
        self.assertNotEqual(protected_view.screenshot, moved.screenshot)
        self.assertEqual(protected_view.visual.elements[0].rect, original_view.visual.elements[0].rect)

    async def test_resized_output_cannot_replace_a_future_full_grid(self):
        from computer_use_mcp import image_delivery

        with patch.object(image_delivery, "_MAX_PNG_BYTES", 4096):
            small, _, _ = await self.visual_publication(size=(2500, 1000))
        full, _, _ = await self.visual_publication(size=(2500, 1000))
        self.assertEqual(full.source_screenshot, small.source_screenshot)
        self.assertNotEqual(full.screenshot, small.screenshot)
        with Image.open(BytesIO(full.screenshot)) as image:
            self.assertEqual(image.size, (2048, 831))

    async def test_capped_visual_uses_the_final_grid_for_inline_input(self):
        from computer_use.visual import render
        from computer_use_mcp import image_delivery

        with (
            patch.object(image_delivery, "_MAX_PNG_BYTES", 4096),
            patch.object(render, "_render_marked", wraps=render._render_marked) as draw,
        ):
            observed, _, images = await self.visual_publication(
                "from computer_use import VisualRef\n"
                "item = app.element(VisualRef(1))\n"
                "saved = item.target\n"
                "item.click()",
                size=(2500, 1000),
            )
        self.assertEqual(draw.call_count, 2)
        self.assertEqual(images, [bytes(observed.screenshot)])
        self.assertLessEqual(len(images[0]), 4096)
        saved = self.runtime.task_namespace["saved"]
        with Image.open(BytesIO(images[0])) as delivered:
            self.assertLess(delivered.width, 2048)
            self.assertEqual(saved._point, (delivered.width / 2, delivered.height / 2))
        self.assertEqual(saved._image.point_mappings(saved._point)[0], (1250, 500))
        self.write.arun.assert_awaited_once()
        self.assertEqual(self.last_target().capture, observed.visual.frame_id)

    async def test_reprinting_visual_text_and_marked_image_keeps_one_presentation(self):
        observed, text, images = await self.visual_publication("print(o.text)\nprint_image(o.screenshot)")
        self.assertEqual(images, [bytes(observed.screenshot)])
        self.assertNotIn("previously delivered or superseded", text)
        self.assertEqual(text.count('v1 "Freight"'), 1)
        self.assertEqual(text.count("Freight"), 1)

    async def test_covered_ocr_keeps_the_original_diagnostics_without_repeating_every_rectangle(self):
        with patch("computer_use.client.computer.build_visual_index", return_value=None):
            observed, text, images = await self.visual_publication()
        self.assertEqual(observed.visual.elements, ())
        self.assertIn("no additional", text)
        self.assertNotIn("recognized text and image-pixel rectangles", text)
        self.assertEqual(images, [bytes(observed.screenshot)])
        explicit = await self.execute("print_image(o.source_screenshot)")
        raw = "\n".join(block["text"] for block in explicit["content"] if block["type"] == "text")
        self.assertIn("Freight", raw)
        self.assertIn("recognized text and image-pixel rectangles", raw)

    async def test_explicit_original_image_is_distinct_from_marked_delivery(self):
        observed, text, images = await self.visual_publication("print_image(o.source_screenshot)")
        self.assertEqual(len(images), 2)
        self.assertIn(bytes(observed.screenshot), images)
        self.assertIn(prepare_image(observed.source_screenshot).png, images)
        self.assertEqual(text.count('v1 "Freight"'), 1)

    async def test_identical_pixels_retain_each_observation_legend_and_current_frame(self):
        observed, text, images = await self.visual_publication(
            'second = app.read(view="both", visual="always")', labels=("Freight", "Cargo")
        )
        self.assertEqual(len(images), 2)
        second = self.runtime.task_namespace["second"]
        self.assertNotEqual(observed.visual.frame_id, second.visual.frame_id)
        self.assertIn('v1 "Freight"', text)
        self.assertIn('v1 "Cargo"', text)
        self.assertIs(self.app._visual, second.visual)

    @staticmethod
    def visual_facts(label):
        return {
            "source": "macOSVision", "status": "complete", "truncated": False, "language": "en",
            "lines": [{"text": label, "rect": {"x": 14, "y": 18, "width": 40, "height": 12}}],
        }

    async def test_composite_ocr_budget_keeps_a_later_members_only_target(self):
        from computer_use.interaction.read.presentation.document import DisplayDocument

        async def read(request):
            if isinstance(request, UIPointer):
                return await self.visual_pointer(request)
            crowded = self.visual_facts("Sheet")
            crowded["lines"] = [
                {"text": f"Cell{i}", "rect": {"x": 11 * (i % 8), "y": 9 * (i // 8), "width": 8, "height": 7}}
                for i in range(64)
            ]
            crowded["lines"][-1] = crowded["lines"][0]
            canvas, notes = InterfaceImagePipeline(self.controller).run(self.app, [
                self.source_part("a", "base", "white", visual=crowded),
                self.source_part("b", "panel", "gray", visual=self.visual_facts("Apply")),
            ])
            self.app._image = canvas
            return publish(
                self.controller, self.app, DisplayDocument(tuple(notes)), canvas.png,
                on_observation=explicit_observation_completed,
            )

        with (
            patch.object(self.controller, "run", new=read),
            patch.object(App, "_visual_text_supported", return_value=True),
        ):
            result = await self.execute("o = app.read(view='both', visual='always')")
            visual = self.runtime.task_namespace["o"].visual
            self.assertTrue(visual.truncated)
            self.assertEqual(len(visual.elements), 64)
            self.assertEqual(visual.elements[-1].label, "Apply")
            self.assertIn('v64 "Apply"', "\n".join(b["text"] for b in result["content"] if b["type"] == "text"))
            await self.execute("from computer_use import VisualRef\napp.element(VisualRef(64)).click()")
        self.write.arun.assert_awaited_once()
        self.assertEqual(self.last_target().capture, "panel")

    async def test_unconfirmed_single_view_keeps_ocr_text_without_an_unusable_numbered_target(self):
        from computer_use.interaction.read.presentation.document import DisplayDocument

        async def read(_request):
            source = self.source_part("a", "old", "gray", visual=self.visual_facts("Freight"))
            source.source = SimpleNamespace(scope_confirmed=False, source_directory=self.app._instance.directory)
            canvas, notes = InterfaceImagePipeline(self.controller).run(self.app, [source])
            self.assertFalse(canvas.pieces[0].scope_confirmed)
            return publish(
                self.controller, None, DisplayDocument(tuple(notes)), canvas.png,
                on_observation=explicit_observation_completed,
            )

        with (
            patch.object(self.controller, "run", new=read),
            patch.object(App, "_visual_text_supported", return_value=True),
        ):
            result = await self.execute('o = app.read(view="both", visual="always")')
        observed = self.runtime.task_namespace["o"]
        text = "\n".join(b["text"] for b in result["content"] if b["type"] == "text")
        self.assertIn("current scope unconfirmed", text)
        self.assertIn("Freight", text)
        self.assertNotIn('v1 "Freight"', text)
        self.assertEqual(observed.visual.elements, ())
        self.assertEqual(observed.screenshot, prepare_image(observed.source_screenshot).png)
        self.assertIsNone(self.app._instance.delivered_image)

    async def test_expired_presentation_supplies_raw_ocr_when_the_legend_was_not_published(self):
        from computer_use.session.operations import OperationDeadlineExceeded

        async def read(_request):
            image = self.capture(self.app, "a", visual=self.visual_facts("Freight"))
            return publish(
                self.controller, self.app, "Tree: unavailable", image.png,
                on_observation=explicit_observation_completed,
            )

        with (
            patch.object(self.controller, "run", new=read),
            patch.object(App, "_visual_text_supported", return_value=True),
            patch.object(self.runtime.presenter, "prepare", side_effect=OperationDeadlineExceeded("test limit")),
        ):
            result = await self.runtime.execute({"executionId": 1, "code": 'app.read(view="both", visual="always")'})
        text = "\n".join(b["text"] for b in result["content"] if b["type"] == "text")
        self.assertTrue(result["isError"])
        self.assertIn("Prepared image: available", text)
        self.assertNotIn('v1 "Freight"', text)
        self.assertIn("Freight", text)
        self.assertIn("Window reference:", text)
        self.assertEqual(sum(b["type"] == "image" for b in result["content"]), 1)

    async def test_different_ocr_captions_remain_visible_on_identical_raw_images(self):
        for number, label in enumerate(("Freight", "Cargo", "Cargo")):
            image = self.capture(self.app, "a", visual=self.visual_facts(label))
            self.runtime.task_namespace[f"raw{number}"] = image.png
        result = await self.execute("print_image(raw0)\nprint_image(raw1)\nprint_image(raw2)")
        text = "\n".join(b["text"] for b in result["content"] if b["type"] == "text")
        self.assertEqual(text.count("Freight"), 1)
        self.assertEqual(text.count("Cargo"), 1)
        self.assertEqual(sum(b["type"] == "image" for b in result["content"]), 2)
        self.assertIs(self.app._instance.delivered_image, self.captures[-1])

    async def test_forced_read_without_provider_evidence_keeps_identical_pixels_unmarked(self):
        previous, _, _ = await self.visual_publication()
        self.controller.transport.capabilities = ("nativeCapture", "nativeVisualText")

        async def read(_request):
            image = self.capture(self.app, "a")
            return publish(
                self.controller, self.app, "Tree: unavailable", image.png,
                on_observation=explicit_observation_completed,
            )

        with patch.object(self.controller, "run", new=read):
            result = await self.execute('o = app.read(view="both", visual="always")')
        current = self.runtime.task_namespace["o"]
        text = "\n".join(b["text"] for b in result["content"] if b["type"] == "text")
        images = [base64.b64decode(b["data"]) for b in result["content"] if b["type"] == "image"]
        self.assertEqual(previous.visual.source, "macOSVision")
        self.assertEqual(previous.source_screenshot, current.source_screenshot)
        self.assertEqual(images, [prepare_image(current.source_screenshot).png])
        self.assertIs(self.app._visual, current.visual)
        self.assertEqual(current.visual.elements, ())
        self.assertEqual(current.visual.source, "unavailable")
        self.assertIn("source=unavailable", text)
        self.assertNotIn('v1 "Freight"', text)

    async def test_an_identical_plain_image_does_not_hide_a_later_unavailable_ocr_reason(self):
        failed = dict(self.visual_facts("ignored"), lines=[], status="unavailable", reason="recognition timeout")
        self.runtime.task_namespace["plain"] = self.capture(self.app, "a").png
        self.runtime.task_namespace["failed"] = self.capture(self.app, "a", visual=failed).png
        result = await self.execute("print_image(plain)\nprint_image(failed)")
        text = "\n".join(b["text"] for b in result["content"] if b["type"] == "text")
        self.assertEqual(text.count("recognition timeout"), 1)
        self.assertEqual(sum(b["type"] == "image" for b in result["content"]), 1)

    async def check_deferred_ocr(self, visual, evidence):
        self.runtime.task_namespace["plain"] = self.capture(self.app, "a").png
        self.runtime.task_namespace["rich"] = self.capture(self.app, "a", visual=visual).png
        # Leave room for a plain caption and a continuation, but not the extra OCR evidence.
        code = f'print("x" * {OutputBuffer.TEXT_LIMIT - 500})\nprint_image(plain)\nprint_image(rich)'
        result = await self.execute(code)
        text = "\n".join(b["text"] for b in result["content"] if b["type"] == "text")
        self.assertNotIn(evidence, text)
        self.assertEqual(sum(b["type"] == "image" for b in result["content"]), 1)
        self.assertIn("print_image(captured_image_1)", text[-180:])
        self.assertIs(self.app._instance.delivered_image, self.captures[0])
        result = await self.execute("print_image(captured_image_1)")
        self.assertIn(evidence, "\n".join(b["text"] for b in result["content"] if b["type"] == "text"))
        self.assertIs(self.app._instance.delivered_image, self.captures[1])
        await self.execute("click(alias)")
        self.assertEqual(self.last_target().capture, self.captures[1].pieces[0].image.target.capture)

    async def test_ocr_upgrade_that_does_not_fit_waits_for_its_own_delivery(self):
        label = "Freight " + "item " * 36 + "cost"
        await self.check_deferred_ocr(self.visual_facts(label), label)

    async def test_ocr_failure_that_does_not_fit_is_retrievable(self):
        reason = "recognition timeout: " + "detail " * 25 + "end"
        failed = dict(self.visual_facts("ignored"), lines=[], status="unavailable", reason=reason)
        await self.check_deferred_ocr(failed, reason)

    async def test_visual_table_keeps_its_windows_canvas_when_mark_drawing_fails(self):
        from computer_use.interaction.read.presentation.document import DisplayDocument

        adopt(self.controller, self.app, {**self.app._instance.directory, "platform": "windows"})

        async def read(_request):
            parts = [
                self.source_part(key, key, color, visual=dict(self.visual_facts(key), source="windowsOCR"))
                for key, color in (("a", "red"), ("b", "blue"))
            ]
            canvas, notes = InterfaceImagePipeline(self.controller).run(self.app, parts)
            self.app._image = canvas
            self.captures.append(canvas)
            return publish(
                self.controller, self.app, DisplayDocument(tuple(notes)), canvas.png,
                on_observation=explicit_observation_completed,
            )

        with (
            patch.object(self.controller, "run", new=read),
            patch.object(App, "_visual_text_supported", return_value=True),
            patch("computer_use.client.computer.render_marks", return_value=None),
        ):
            result = await self.execute('o = app.read(view="both", visual="always")')
        text = "\n".join(b["text"] for b in result["content"] if b["type"] == "text")
        self.assertIn("text only", text)
        self.assertIn("recognized text and image-pixel rectangles", text)
        self.assertEqual(sum(b["type"] == "image" for b in result["content"]), 1)
        self.assertIs(self.app._instance.delivered_image, self.captures[-1])
        await self.execute("from computer_use import VisualRef\nitem = app.element(VisualRef(2)).target")
        self.assertEqual(self.runtime.task_namespace["item"]._binding.capture, "b")

    async def test_bound_visual_view_releases_its_full_size_overlay_and_reprints_once(self):
        observed, _, images = await self.visual_publication(size=(2500, 1000))
        self.assertIs(observed.get("marked"), observed.screenshot)
        encoded = []

        def count(payload):
            encoded.append(len(payload))
            return base64.b64encode(payload)

        with (
            patch("computer_use_mcp.runtime.base64", new=SimpleNamespace(b64encode=count)),
            patch("computer_use_mcp.runtime.prepare_image", side_effect=AssertionError("unexpected PNG encoding")),
        ):
            result = await self.execute("print_image(bytes(o.screenshot))\nprint_image(o.screenshot)")
        self.assertEqual(encoded, [len(images[0])])
        self.assertEqual([base64.b64decode(b["data"]) for b in result["content"] if b["type"] == "image"], images)

    def test_retaining_a_public_view_releases_transport_strings_including_nested_windows(self):
        from computer_use_mcp.image_presentation import PresentationImages

        class Encoded(str):
            pass

        images = PresentationImages()
        source = self.capture(self.app, "a").png
        window = prepare_image(source)
        parent = replace(window, members=(window,))
        first = Encoded("member")
        second = Encoded("canvas")
        refs = weakref.ref(first), weakref.ref(second)
        view = images.create((b"fingerprint", parent, second, None, None, ((b"x", window, first, None, None, ()),)))
        del first, second
        self.assertIs(images.prepared(view)[1], parent)
        self.assertTrue(all(ref() is None for ref in refs))
        alias = bytes(view)
        weak = weakref.ref(view)
        del view
        gc.collect()
        self.assertIsNone(weak())
        self.assertIsNone(images.prepared(alias))

    async def test_inline_visual_center_does_not_publish_or_borrow_raw_coordinates(self):
        window = ref(self.app, "a")
        scope = f"window={window}"
        self.runtime.task_namespace["baseline"] = lambda: self.app._instance.delivered_image
        observed, text, images = await self.visual_publication(
            "from computer_use import VisualRef, ComputerUseError\n"
            "chosen = next(entry.ref for entry in o.visual.elements if entry.label == 'Freight')\n"
            f"item = app.element(VisualRef(chosen), {scope})\n"
            "saved = item.target\n"
            "assert baseline() is None\n"
            "try:\n"
            f"    app.point((20, 30), {scope})\n"
            "except ComputerUseError as error:\n"
            "    assert error.code == 'snapshot_expired'\n"
            "else:\n"
            "    raise AssertionError('An unpublished visual region granted arbitrary coordinates')\n"
            "item.click()",
            size=(2500, 1000), fixed=True, visual="auto",
        )
        self.assertEqual(self.write.arun.await_count, 1)
        self.assertEqual(self.last_target().capture, observed.visual.frame_id)
        saved = self.runtime.task_namespace["saved"]
        self.assertEqual(saved._point, (992, 396.5))
        self.assertEqual(saved._image.point_mappings(saved._point)[0], (1250, 500))
        self.assertIn('v1 "Freight"', text)
        self.assertEqual(images, [bytes(observed.screenshot)])
        with patch.object(self.controller, "run", new=self.visual_pointer):
            await self.execute("app.click(at=saved)")
        self.assertEqual(self.write.arun.await_count, 2)
        self.assertEqual(self.last_target().capture, observed.visual.frame_id)

    async def test_inline_visual_uses_the_new_app_frame_over_a_previous_delivery(self):
        await self.execute("observe(app, 'b')")
        prior = self.captures[-1]
        self.runtime.task_namespace["previous"] = lambda: self.app._instance.delivered_image is prior
        current, _, _ = await self.visual_publication(
            "from computer_use import VisualRef\n"
            "item = app.element(VisualRef(1))\n"
            "assert previous()\n"
            "item.click()"
        )
        self.assertEqual(self.write.arun.await_count, 1)
        self.assertNotEqual(self.last_target().capture, prior.pieces[0].image.target.capture)
        self.assertEqual(self.last_target().capture, current.visual.frame_id)

    async def test_inline_visual_has_no_authority_after_scope_exit_without_delivery(self):
        _, _, images = await self.visual_publication(
            "from computer_use import VisualRef\n"
            "item = app.element(VisualRef(1))\n"
            "saved = item.target\n"
            "item.click()",
            omit_image=True,
        )
        self.assertEqual(self.write.arun.await_count, 1)
        self.assertEqual(images, [])
        self.assertIsNone(self.app._instance.delivered_image)
        await self.assert_saved_visual_unavailable()
        result = await self.runtime.execute({"executionId": 2, "code": "item.click()"})
        self.assertTrue(result.get("isError"))
        self.assertIn("requires a delivered image", result["content"][-1]["text"])
        self.assertNotIn("then act in a later call", result["content"][-1]["text"])
        self.assertEqual(self.write.arun.await_count, 1)

    async def test_global_visual_center_is_script_local_until_delivered(self):
        connection = self.global_connection()
        code = "from computer_use import VisualRef\nsaved = app.element(VisualRef(1)).target\n"
        observed, _, images = await self.visual_publication(
            code + "computer.click(target=saved)", omit_image=True, size=(2500, 1000),
        )
        self.assertEqual(images, [])
        self.assertEqual([method for method, _ in connection.requests], ["begin", "execute", "finish"])
        locator = connection.requests[0][1]["intent"]["parameters"]["windowPoint"]
        self.assertEqual(locator["target"]["capture"], observed.visual.frame_id)
        self.assertEqual(locator["point"], {"x": 1250, "y": 500})

        async def assert_not_sent(operation):
            sent = len(connection.requests)
            result = await self.runtime.execute({"executionId": len(self.events) + 1, "code": operation})
            self.assertTrue(result.get("isError"))
            self.assertIn("not been delivered", result["content"][-1]["text"])
            self.assertEqual(len(connection.requests), sent)

        await assert_not_sent("computer.click(target=saved)")
        current, _, images = await self.visual_publication(code)
        self.assertTrue(images)
        await self.execute("computer.click(target=saved)")
        locator = connection.requests[-3][1]["intent"]["parameters"]["windowPoint"]
        self.assertEqual(locator["target"]["capture"], current.visual.frame_id)
        self.runtime.executor.call(images_state.reset_image_delivery)
        await assert_not_sent("computer.scroll('down', target=saved)")

    async def test_stopped_image_keeps_its_evidence_and_target_without_recommending_more_input(self):
        stop = ExecutionCancellation()
        image = self.capture(self.app, "a", visual=self.visual_facts("Freight"))
        self.runtime.task_namespace.update(pic=image.png, stop_now=stop.cancel)
        result = await self.runtime.execute(
            {"executionId": 1, "code": "print_image(pic)\nstop_now()\nclick(alias)"}, cancellation=stop,
        )
        self.assertTrue(result["isError"])
        self.write.arun.assert_not_awaited()
        text = "\n".join(b["text"] for b in result["content"] if b["type"] == "text")
        picture, = [b for b in result["content"] if b["type"] == "image"]
        for caption in (text, picture["_meta"]["computer-use"]["caption"]):
            self.assertIn("Freight", caption)
            self.assertIn(f"Window reference: {ref(self.app, 'a')}", caption)
            self.assertNotIn("Preview this point", caption)
            self.assertNotIn("click(", caption)
        self.assertIs(self.app._instance.delivered_image, image)
        resumed = await self.execute("print_image(pic)\nclick(alias)")
        self.assertIn("App click:", resumed["content"][0]["text"])
        self.assertEqual(self.last_target(), image.pieces[0].image.target)

    async def test_cancelled_script_clears_visual_authority_from_copied_contexts(self):
        from computer_use.session.visual_continuation import (
            script_visual_coordinates,
            script_visual_target,
            visual_frame,
        )

        stop = ExecutionCancellation()
        self.runtime.task_namespace.update(snapshot=copy_context, cancel_now=stop.cancel)
        observed, _, images = await self.visual_publication(
            "from computer_use import VisualRef\n"
            "item = app.element(VisualRef(1))\n"
            "saved = item.target\n"
            "inherited = snapshot()\n"
            "cancel_now()\n"
            "item.click()",
            omit_image=True, cancellation=stop,
        )
        self.assertTrue(stop.cancelled.is_set())
        self.assertEqual(images, [])
        saved = self.runtime.task_namespace["saved"]
        inherited = self.runtime.task_namespace["inherited"]
        self.assertIsNone(inherited.run(script_visual_coordinates, None))
        self.assertIsNone(inherited.run(visual_frame, observed.visual))
        self.assertFalse(inherited.run(script_visual_target, saved._image, images_state.image_delivery_epoch()))
        await self.assert_saved_visual_unavailable()
        self.write.arun.assert_not_awaited()

    async def test_inline_visual_fallback_rejects_an_old_table_and_another_window(self):
        selected = ref(self.app, "a")
        observed, _, _ = await self.visual_publication(
            "from computer_use import VisualRef, ComputerUseError\n"
            f"old = app.element(VisualRef(1), window={selected})\n"
            f"fresh = app.read(view='image', window={selected}, visual='always')\n"
            "try:\n"
            "    old.click()\n"
            "except ComputerUseError as error:\n"
            "    assert error.code == 'stale_frame'\n"
            "else:\n"
            "    raise AssertionError('An old visual element followed a new table')\n"
            "try:\n"
            f"    app.element(VisualRef(1), window={ref(self.app, 'b')}).click()\n"
            "except ComputerUseError as error:\n"
            "    assert error.code == 'stale_target'\n"
            "else:\n"
            "    raise AssertionError('A reference crossed window scopes')\n"
            f"app.element('Cargo', window={selected}, timeout_ms=0).click()",
            fixed=True, labels=("Freight", "Cargo"),
        )
        self.assertEqual(self.write.arun.await_count, 1)
        self.assertNotEqual(self.last_target().capture, observed.visual.frame_id)
        self.assertEqual(self.last_target().capture, self.runtime.task_namespace["fresh"].visual.frame_id)

    async def test_identical_prior_pixels_cannot_acknowledge_a_new_unpublished_visual_target(self):
        first, _, _ = await self.visual_publication()
        current, _, images = await self.visual_publication(
            "from computer_use import VisualRef\n"
            "item = app.element(VisualRef(1))\n"
            "saved = item.target\n"
            "item.click()",
            labels=("Cargo",), omit_image=True,
        )
        self.assertEqual(first.source_screenshot, current.source_screenshot)
        self.assertEqual(images, [])
        self.assertEqual(self.write.arun.await_count, 1)
        self.assertEqual(self.last_target().capture, current.visual.frame_id)
        await self.assert_saved_visual_unavailable()
        self.write.arun.assert_awaited_once()

    async def test_windows_auto_preserves_the_last_image_slot_for_the_same_window(self):
        self.controller.transport.platform = "windows"
        self.controller.transport.capabilities = ("nativeCapture", "nativeVisualText")
        adopt(self.controller, self.app, {**directory(surface("a")), "platform": "windows"})

        async def read(request):
            image = self.capture(self.app, "a").png if request.view == "both" else None
            return publish(
                self.controller, self.app, "Document text: Open items", image,
                on_observation=explicit_observation_completed,
            )

        # Exactly one body, one caption and one image still fit.
        self.runtime.task_namespace["block"] = lambda: self.runtime.emit({"type": "text", "text": "prior content"})
        with patch.object(self.controller, "run", new=read):
            result = await self.execute(
                f"for _ in range({OutputBuffer.BLOCK_LIMIT - 3}): block()\n"
                f"o = app.read(view='both', visual='auto', window={ref(self.app, 'a')})"
            )
        body, caption, image = result["content"][-3:]
        self.assertIn("Open items", body["text"])
        self.assertIn("Image: window", caption["text"])
        self.assertEqual(image["type"], "image")
        self.assertEqual(base64.b64decode(image["data"]), self.runtime.task_namespace["o"].screenshot)

    async def test_app_automatic_recognition_uses_each_current_member_once(self):
        await self.automatic_recognition("macos", "macOSVision")

    async def test_windows_automatic_recognition_delivers_one_member_aware_observation(self):
        await self.automatic_recognition("windows", "windowsOCR")

    async def automatic_recognition(self, platform, provider):
        from computer_use.interaction.read.presentation.document import DisplayDocument
        from computer_use.session.capture_options import visual_text_requested, window_visual_text

        # The host exposes its body. A separate panel draws its own button.
        # A verdict based on the concatenated app tree silently loses the panel.
        facts = directory(surface("a"), surface("b", parent="a"))
        adopt(self.controller, self.app, {**facts, "platform": platform})
        self.controller.transport.platform = platform
        self.controller.transport.capabilities = ("nativeCapture", "nativeVisualText")
        observed = []
        requests = []

        async def read(request):
            if isinstance(request, UIPointer):
                return await self.visual_pointer(request)
            observed.append(request.view)
            text = "Document text: Already covered"
            if request.view == "tree":
                return publish(
                    self.controller, self.app, "Probe only. " + text, None,
                    on_observation=explicit_observation_completed,
                )
            parts = []
            for key, name, sparse in (("a", "Body", False), ("b", "Apply", True)):
                tree = SimpleNamespace(capture=SimpleNamespace(visual_text_needed=lambda value=sparse: value))
                with window_visual_text(tree):
                    requests.append((key, visual_text_requested()))
                    facts = {**self.visual_facts(name), "source": provider} if visual_text_requested() else None
                    parts.append(self.source_part(key, "capture-" + key, "white", visual=facts))
            canvas, notes = InterfaceImagePipeline(self.controller).run(self.app, parts)
            self.app._image = canvas
            return publish(
                self.controller, self.app, DisplayDocument.join((text, *notes)), canvas.png,
                on_observation=explicit_observation_completed,
            )

        with patch.object(self.controller, "run", new=read):
            result = await self.execute("o = app.read(view='both', visual='auto')")
            blocks = result["content"]
            text = "\n".join(b["text"] for b in blocks if b["type"] == "text")
            self.assertNotIn("Probe only", text)
            self.assertEqual((observed, requests), (["both"], [("a", False), ("b", True)]))
            self.assertEqual(sum(b["type"] == "image" for b in blocks), 1)
            self.assertIn('v1 "Apply"', text)
            self.assertIn(f"source={provider}", text)
            await self.execute("from computer_use import VisualRef\napp.element(VisualRef(1)).click()")
        self.write.arun.assert_awaited_once()
        self.assertEqual(self.last_target().capture, "capture-b")

    async def test_scaled_visual_center_keeps_the_opaque_child_pixel_after_mark_reuse(self):
        from computer_use.interaction.read.presentation.document import DisplayDocument
        from computer_use.visual import render

        adopt(self.controller, self.app, directory(surface("a"), surface("b", parent="a")))

        async def read(request):
            if isinstance(request, UIPointer):
                return await self.visual_pointer(request)
            number = len(self.captures)
            facts = self.visual_facts(("Export", "Share")[number])
            facts["lines"][0]["rect"]["x"] = 35  # Center x=55. Child is transparent at x=54.
            # The parent is fitted to 2048 pixels. The child gives the composite a 1:1 grid.
            parent = self.source_part("a", f"base{number}", "red", size=(2048, 82))
            parent.image = replace(
                parent.image, coordinates={"nativeSpace": "screen", "toNative": (2400 / 2048, 0, 0, 96 / 82, 0, 0)},
            )
            canvas, notes = InterfaceImagePipeline(self.controller).run(self.app, [
                parent,
                self.source_part("b", f"child{number}", (0, 0, 0, 0), visual=facts, opaque=(55, 18, 59, 30)),
            ])
            pixels = replace(canvas, delivered_coordinates=None)
            self.assertEqual(pixels.hit((55, 24))[0].window, "b")
            self.assertEqual(pixels.hit((54.75, 24))[0].window, "a")
            self.app._image = canvas
            self.captures.append(canvas)
            return publish(
                self.controller, self.app, DisplayDocument(tuple(notes)), canvas.png,
                on_observation=explicit_observation_completed,
            )

        with (
            patch.object(self.controller, "run", new=read),
            patch.object(App, "_visual_text_supported", return_value=True),
            patch.object(render, "_render_marked", wraps=render._render_marked) as draw,
        ):
            select = "item = app.element(VisualRef(1))\nsaved = item.target\nitem.click()"
            await self.execute(
                "from computer_use import VisualRef\nfirst = app.read(view='both', visual='always')\n" + select
            )
            first = self.runtime.task_namespace["saved"]
            result = await self.execute("second = app.read(view='both', visual='always')")
            await self.execute(select)
        self.assertEqual(draw.call_count, 1)
        second = self.runtime.task_namespace["second"]
        self.assertTrue(any('v1 "Share"' in part.get("text", "") for part in result["content"]))
        (received,) = (base64.b64decode(part["data"]) for part in result["content"] if part["type"] == "image")
        self.assertEqual(received, bytes(second.screenshot))
        with Image.open(BytesIO(second.source_screenshot)) as source, Image.open(BytesIO(received)) as shown:
            self.assertEqual((source.size, shown.size), ((2400, 96), (2048, 117)))
        sent = [call.args[0].target.capture for call in self.write.arun.await_args_list]
        self.assertEqual(sent, ["child0", "child1"])
        self.assertEqual(first._binding.capture, "child0")
        self.assertEqual(self.runtime.task_namespace["saved"]._binding.capture, "child1")
        # A caller's raw point at x=54.75 in the source remains on the parent.
        await self.execute("click(app, (45.26, 19.75))")
        self.assertEqual(self.last_target().capture, "base1")

    async def test_visual_frame_tracks_the_member_drawing_through_a_transparent_child(self):
        from computer_use.interaction.read.presentation.document import DisplayDocument

        adopt(self.controller, self.app, directory(surface("a"), surface("b", parent="a")))

        async def read(request):
            if isinstance(request, UIPointer):
                return await self.visual_pointer(request)
            canvas, notes = InterfaceImagePipeline(self.controller).run(self.app, [
                self.source_part("a", "base", "red", visual=self.visual_facts("Export")),
                self.source_part("b", "transparent", (0, 0, 0, 0)),
            ])
            self.assertEqual([p.window for p in canvas.point_mappings((34, 24))[1]], ["b", "a"])
            self.assertEqual(canvas.hit((34, 24))[0].window, "a")
            self.app._image = canvas
            return publish(
                self.controller, self.app, DisplayDocument(tuple(notes)), canvas.png,
                on_observation=explicit_observation_completed,
            )

        with (
            patch.object(self.controller, "run", new=read),
            patch.object(App, "_visual_text_supported", return_value=True),
        ):
            for key in ("a", "b"):
                with self.subTest(refreshed=key):
                    code = (
                        "from computer_use import VisualRef\n"
                        "o = app.read(view='both', visual='always')\n"
                        "item = app.element(VisualRef(1))\n"
                        f"later = capture(alias, {key!r})\n"
                        "saved = item.target\n"
                        "item.click()"
                    )
                    result = await self.runtime.execute({"executionId": len(self.events) + 1, "code": code})
                    self.assertFalse(result.get("isError"), result.get("content", [])[-1:])
                    self.write.arun.assert_awaited_once()
                    self.assertEqual(self.runtime.task_namespace["saved"]._binding, self.last_target())
                    self.assertEqual(self.last_target().capture, "base")
                    self.write.arun.reset_mock()
        connection = self.global_connection()
        await self.execute("computer.click(target=saved)")
        locator = connection.requests[0][1]["intent"]["parameters"]["windowPoint"]
        self.assertEqual(locator["target"]["capture"], "base")

    async def test_inline_visual_keeps_its_capture_across_alias_reads_but_not_an_epoch_reset(self):
        code = (
            "from computer_use import VisualRef\n"
            "item = app.element(VisualRef(1))\n"
            "later = capture(alias, 'a')\n"
            "saved = item.target\n"
            "item.click()\n"
            "reset_epoch()\n"
        )
        self.runtime.task_namespace["reset_epoch"] = lambda: self.runtime.executor.call(images_state.reset_image_delivery)
        await self.visual_publication(code)
        self.write.arun.assert_awaited_once()
        self.assertEqual(self.last_target(), self.captures[0].pieces[0].image.target)
        await self.assert_saved_visual_unavailable()
        self.write.arun.assert_awaited_once()

    async def test_visual_action_and_preview_share_the_fixed_windows_projected_frame(self):
        _, text, _ = await self.visual_publication(size=(2500, 1000), fixed=True, visual="auto")
        self.assertEqual(len(self.captures), 1)
        self.assertIn("from computer_use import VisualRef", text)
        self.assertIn(f"app.element(VisualRef(n), window={ref(self.app, 'a')})", text)
        await self.execute(
            "from computer_use import VisualRef\n"
            f"item = app.element(VisualRef(1), window={ref(self.app, 'a')})\n"
            "saved = item.target"
        )
        saved = self.runtime.task_namespace["saved"]
        self.assertEqual(saved._point, (992, 396.5))
        self.assertEqual(saved._binding, self.captures[-1].pieces[0].image.target)
        with patch.object(self.controller, "run", new=AsyncMock(return_value="sent")) as run:
            await self.execute("item.click()")
        request = run.await_args.args[0]
        self.assertEqual(request.points, (saved._point,))
        pixel, (piece,) = request.image.point_mappings(request.points[0])
        self.assertEqual(pixel, (1250, 500))
        self.assertEqual(piece.image.target, saved._binding)

    async def test_visual_handle_preserves_its_delivered_capture_after_an_alias_reads(self):
        for fixed in (False, True):
            with self.subTest(fixed=fixed):
                await self.visual_publication(size=(2500, 1000), fixed=fixed)
                source = self.captures[-1].pieces[0].image.target
                window = ref(self.app, "a") if fixed else None
                await self.execute(
                    f"from computer_use import VisualRef\nitem = app.element(VisualRef(1), window={window})"
                )
                await self.execute("observe(alias, 'a')")
                self.assertNotEqual(self.captures[-1].pieces[0].image.target.capture, source.capture)
                with patch.object(self.controller, "run", new=self.visual_pointer):
                    await self.execute("item.click()")
                self.assertEqual(self.last_target(), source)
                args = self.write.arun.call_args.args[0].intent.parameters
                self.assertEqual((args["x"], args["y"]), (1250, 500))
                self.assertIn(source.capture, self.controller.interfaces.windows.capture_references())

    async def test_visual_capture_pin_expires_with_the_delivered_index(self):
        import gc
        import weakref

        await self.visual_publication()
        original = self.captures[0].pieces[0].image.target.capture
        index = weakref.ref(self.runtime.task_namespace["o"].visual)
        await self.execute("observe(alias, 'a')")
        self.assertIn(original, self.controller.interfaces.windows.capture_references())
        await self.visual_publication()
        gc.collect()
        self.assertIsNone(index())
        self.assertNotIn(original, self.controller.interfaces.windows.capture_references())

    async def test_identical_alias_pixels_do_not_invalidate_visual_reference(self):
        await self.visual_publication()
        await self.execute("from computer_use import VisualRef\nitem = app.element(VisualRef(1))")
        await self.execute("observe(alias, 'a')")
        first, second = self.captures
        self.assertEqual(first.png, second.png)
        with patch.object(self.controller, "run", new=self.visual_pointer):
            await self.execute("item.click()")
        self.write.arun.assert_awaited_once()
        self.assertEqual(self.last_target(), first.pieces[0].image.target)

    async def test_stopped_or_interrupted_preview_keeps_coordinates_without_suggesting_a_click(self):
        await self.execute("observe(window, 'a')")
        stop = ExecutionCancellation()
        self.runtime.task_namespace["stop_now"] = stop.cancel
        code = f"p = app.point((20, 30), window={ref(self.app, 'a')})\np.preview()\nstop_now()\nclick(alias)"
        result = await self.runtime.execute({"executionId": 32, "code": code}, cancellation=stop)
        self.assertTrue(result["isError"])
        self.write.arun.assert_not_awaited()
        streamed = [e["output"] for e in self.events if e.get("executionId") == 32 and "output" in e]
        for name, blocks in (("stopped", result["content"]), ("interrupted", streamed)):
            with self.subTest(name=name):
                text, image = blocks
                for caption in (text["text"], image["_meta"]["computer-use"]["caption"]):
                    self.assertIn("Point preview (20, 30) on the 164x118 screenshot", caption)
                    self.assertIn("rulers", caption)
                    self.assertNotIn("click the retained point", caption)
        resumed = await self.execute("p.preview()")
        self.assertIn("click the retained point", resumed["content"][0]["text"])

    async def test_preview_does_not_veto_a_click_even_when_the_crop_is_omitted(self):
        await self.execute("observe(window, 'a')")
        await self.execute(f"p = app.point((20, 30), window={ref(self.app, 'a')})")
        with patch.object(OutputBuffer, "TEXT_LIMIT", 1):
            omitted = await self.runtime.execute({"executionId": 2, "code": "p.preview()"})
        self.assertFalse(any(block["type"] == "image" for block in omitted["content"]))
        self.controller.port.calls.public_call = nullcontext
        self.controller.interfaces.write = self.write
        with patch(
            "computer_use.interaction.write.ui.pipeline.refresh_input_scope",
            AsyncMock(return_value=self.app._instance.directory),
        ):
            await self.execute("app.click(at=p)")
            self.write.arun.assert_awaited_once()
            result = await self.execute("png = p.preview()\nprint_image(png)\npng.clear()\napp.click(at=p)")
            images = [b for b in result["content"] if b["type"] == "image"]
            self.assertEqual(len(images), 1)
            self.assertIn("Point preview", images[0]["_meta"]["computer-use"]["caption"])
            self.assertNotIn("observationScope", images[0]["_meta"]["computer-use"])
        self.assertEqual(self.write.arun.await_count, 2)
        for call in self.write.arun.await_args_list:
            action = call.args[0]
            self.assertEqual((action.intent.parameters["x"], action.intent.parameters["y"]), (20, 30))
            self.assertEqual(action.target.capture, self.captures[0].pieces[0].image.target.capture)


    def enable_mock_writes(self):
        self.controller.port.calls.public_call = nullcontext
        self.controller.interfaces.write = self.write
        self.enterContext(patch(
            "computer_use.interaction.write.ui.pipeline.refresh_input_scope",
            AsyncMock(return_value=self.app._instance.directory),
        ))

    def visual_read(self, size=(1200, 800)):
        self.enable_mock_writes()
        self.controller.port.connection.capabilities = ("nativeVisualText",)
        self.runtime.task_namespace["VisualRef"] = VisualRef
        original = self.controller.run

        async def run(request):
            if not isinstance(request, ObserveUI):
                return await original(request)
            visual = {
                "source": "macOSVision", "status": "complete", "language": "en-US", "truncated": False,
                "lines": [{"text": "Export", "rect": {"x": 980, "y": 490, "width": 40, "height": 20}}],
            }
            if request.owner is self.app:
                frame = self.capture(self.window, "a", size, "green", visual=visual)
            else:
                frame = self.capture(self.window, "a", size, "red")
            return publish(self.controller, self.window, "Observed a", frame.png)

        self.controller.run = run
        a = ref(self.app, "a")
        return f"s = app.read(view='image', visual='always', window={a})\nv = app.element(VisualRef(1), window={a})"

    async def test_visual_actions_map_the_delivered_canvas_back_to_the_ocr_center(self):
        response = await self.execute(self.visual_read((2048, 1536)))
        block, = (b for b in response["content"] if b["type"] == "image")
        with Image.open(BytesIO(base64.b64decode(block["data"]))) as delivered:
            self.assertLess(delivered.width, 2048)
        for code in ("v.click()", "v.scroll('down')", "app.click(at=v.target)"):
            with self.subTest(code=code):
                await self.execute(code)
                request = self.write.arun.call_args.args[0]
                self.assertEqual(request.target.capture, "capture-0")
                self.assertAlmostEqual(request.intent.parameters["x"], 1000)
                self.assertAlmostEqual(request.intent.parameters["y"], 500)

    async def test_visual_actions_keep_their_own_observed_frame_across_alias_reads(self):
        read = self.visual_read()
        alias_read = f"other = alias.read(view='image', window={ref(self.app, 'a')})"
        await self.execute(alias_read)
        await self.execute(read + "\nv.click()")
        self.write.arun.assert_awaited_once()
        self.assertEqual(self.last_target().capture, "capture-1")
        await self.execute("p = v.target")
        await self.execute(alias_read)
        self.assertNotEqual(self.captures[-1].pieces[0].image.target.capture, "capture-1")
        for code in ("v.click()", "v.scroll('down')", "app.click(at=v.target)", "app.click(at=p)"):
            self.write.arun.reset_mock()
            await self.execute(code)
            self.write.arun.assert_awaited_once()
            self.assertEqual(self.last_target().capture, "capture-1")
            self.assertEqual(self.write.arun.call_args.args[0].intent.parameters["x"], 1000)

    async def test_thread_pool_preview_is_delivered_alongside_one_click(self):
        self.enable_mock_writes()
        await self.execute("observe(window, 'a')")
        code = (
            "from concurrent.futures import ThreadPoolExecutor\n"
            f"p = app.point((20, 30), window={ref(self.app, 'a')})\n"
            "with ThreadPoolExecutor(1) as pool:\n    png = pool.submit(p.preview).result()\n"
            "app.click(at=p)"
        )
        result = await self.runtime.execute({"executionId": 2, "code": code})
        self.assertFalse(result.get("isError"), result)
        self.assertEqual(sum(b["type"] == "image" for b in result["content"]), 1)
        self.write.arun.assert_awaited_once()

    async def test_omitted_preview_keeps_the_diagnostic_and_original_point(self):
        self.enable_mock_writes()
        await self.execute("observe(window, 'a')")
        await self.execute(f"p = app.point((20, 30), window={ref(self.app, 'a')})")
        with patch.object(OutputBuffer, "TEXT_LIMIT", 1024):
            result = await self.runtime.execute({"executionId": 3, "code": "p.preview()\nprint('x' * 990)"})
        self.assertFalse(any(b["type"] == "image" for b in result["content"]))
        # The continuation also exceeds the text budget. Retain stdout up to the terminal diagnostic.
        diagnostic = result["_meta"]["computer-use"]["terminalDiagnostic"]
        self.assertIn("image continuation did not fit", diagnostic)
        text = result["content"][0]["text"]
        self.assertEqual(len(text.encode()), 1024)
        self.assertTrue(text.startswith("x" * 800))
        self.assertTrue(text.endswith(diagnostic))
        await self.execute("app.click(at=p)")
        self.write.arun.assert_awaited_once()

    async def test_preview_does_not_split_accepted_text_past_the_block_limit(self):
        await self.execute("observe(window, 'a')")
        await self.execute(f"p = app.point((20, 30), window={ref(self.app, 'a')})")
        self.runtime.task_namespace["emit_block"] = lambda: self.runtime.emit({"type": "text", "text": "prefix"})
        result = await self.runtime.execute({
            "executionId": 3,
            "code": "for i in range(126): emit_block()\nprint('before')\np.preview()\nprint('after')",
        })
        self.assertFalse(any(b["type"] == "image" for b in result["content"]))
        self.assertIn("before\nafter", [block["text"] for block in result["content"]])
        self.assertIn("Output limit reached", result["content"][-1]["text"])

    async def test_deferred_preview_can_be_retrieved_after_explicit_click(self):
        self.enable_mock_writes()
        await self.execute("observe(window, 'a')")
        await self.execute(f"p = app.point((20, 30), window={ref(self.app, 'a')})")
        # One slot between the two prints fits a continuation, but not a caption and an image.
        with patch.object(OutputBuffer, "BLOCK_LIMIT", 3):
            result = await self.execute("print('before')\noriginal = p.preview()\nprint('after')")
        before, note, after = result["content"]
        self.assertEqual((before["text"], after["text"]), ("before", "after"))
        self.assertIn("print_image(captured_image_1)", note["text"])
        await self.execute("app.click(at=p)")
        self.write.arun.assert_awaited_once()
        fetched = await self.execute("print_image(captured_image_1)")
        image, = (b for b in fetched["content"] if b["type"] == "image")
        self.assertEqual(base64.b64decode(image["data"]), self.runtime.task_namespace["original"])
        self.write.arun.assert_awaited_once()

    async def test_corrected_point_keeps_its_capture_after_an_omitted_preview(self):
        self.enable_mock_writes()
        await self.execute("observe(window, 'a')")
        await self.execute(f"p = app.point((20, 30), window={ref(self.app, 'a')})")
        with patch.object(OutputBuffer, "TEXT_LIMIT", 1):
            omitted = await self.runtime.execute({"executionId": 2, "code": "p.preview()"})
        self.assertFalse(any(block["type"] == "image" for block in omitted["content"]))
        await self.execute("app.click(at=p.at((40, 30)))")
        self.write.arun.assert_awaited_once()
        action = self.write.arun.call_args.args[0]
        self.assertEqual((action.intent.parameters["x"], action.intent.parameters["y"]), (40, 30))
        self.assertEqual(action.target.capture, self.captures[0].pieces[0].image.target.capture)

    async def test_attached_menu_model_coordinates_keep_host_and_exact_popup_receiver(self):
        item = self.app._instance.members["b"]
        item["content"] = {"kind": "menu", "host": "a", "evidence": "AXChildren"}
        result = await self.execute("observed = compose(app, ('a', 'b'))")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertNotIn(f"window={ref(self.app, 'b')}", text)
        await self.click(self.window, (140, 30))
        self.assertEqual(self.last_target().root_window, "b")
        self.assertEqual(self.write.arun.call_args.args[0].intent.parameters["x"], 20)

    async def test_attached_menu_click_receipt_keeps_delivered_host_alias(self):
        self.app._instance.members["b"]["content"] = {"kind": "menu", "host": "a", "evidence": "AXChildren"}
        self.controller.engine.execute = AsyncMock(return_value={"status": "dispatched", "detail": "Click sent"})

        async def write(request, _control):
            receipt = await ExecuteNativeWrite(self.controller).arun(
                ActionPlan(request, target=request.target), Control()
            )
            action_completed(receipt)
            return receipt

        self.write.arun.side_effect = write
        delivered = await self.execute("compose(app, ('a', 'b'))")
        caption = next(block for block in delivered["content"] if block["type"] == "image")["_meta"]["computer-use"][
            "caption"
        ]
        self.assertIn(f"window={ref(self.app, 'a')}", caption)
        self.assertNotIn(f"window={ref(self.app, 'b')}", caption)
        result = await self.execute("click(window, (140, 30))")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn(f"Window {ref(self.app, 'a')} / click", text)
        self.assertNotIn(f"Window {ref(self.app, 'b')} / click", text)
        native = self.controller.engine.execute.await_args.args[1]
        self.assertEqual(native.root_window, "b")
        self.assertIs(native, self.last_target())

    async def test_delayed_menu_image_does_not_bind_to_replacement_host(self):
        menu = {**self.app._instance.members["b"], "content": {"kind": "menu", "host": "a", "evidence": "AXChildren"}}
        adopt(self.controller, self.app, directory(surface("a"), menu))
        image = self.capture(self.app, "b")
        adopt(self.controller, self.app, directory(surface("a", scope="replacement"), menu))
        replacement = WindowIdentity.of(self.app._instance.members["a"])
        self.runtime.task_namespace["late_menu"] = image
        result = await self.execute("print_image(late_menu.png)")
        caption = next(block for block in result["content"] if block["type"] == "image")["_meta"]["computer-use"][
            "caption"
        ]
        self.assertNotIn(replacement, self.app._instance.window_images)
        self.assertNotIn(f"window={ref(self.app, 'a')}", caption)
        await self.click(self.app)
        self.assertEqual(self.last_target().root_window, "b")

    async def test_delayed_shared_pixels_do_not_bind_to_replacement_ax_source(self):
        source = {
            **self.app._instance.members["b"],
            "content": {"kind": "unknown", "host": "a", "evidence": "nativeWindowID"},
        }
        adopt(self.controller, self.app, directory(surface("a"), source))
        image = self.capture(self.app, "a")
        replacement = {**surface("b", scope="replacement"), "content": source["content"]}
        adopt(self.controller, self.app, directory(surface("a"), replacement))
        self.runtime.task_namespace["late_shared"] = image
        await self.execute("print_image(late_shared.png)")
        self.assertNotIn(WindowIdentity.of(replacement), self.app._instance.window_images)
        await self.click(self.window)
        self.assertEqual(self.last_target().root_window, "a")

    async def test_repeated_partial_images_keep_gap_once_and_deliver_current_pixels(self):
        self.runtime.task_namespace.update(
            gap=ObservationGap("tree", "observation_incomplete", "Auxiliary AX children unavailable"),
            other_gap=ObservationGap("tree", "observation_incomplete", "Other source missing"),
        )
        result = await self.execute("observe(app, 'a', (), (gap,), 'red')\nobserve(app, 'a', (), (gap,), 'blue')")
        self.assertEqual(sum(block["type"] == "image" for block in result["content"]), 1)
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertEqual(text.count("Auxiliary AX children unavailable"), 1)
        image = next(block for block in result["content"] if block["type"] == "image")
        with Image.open(BytesIO(base64.b64decode(image["data"]))) as png:
            self.assertEqual(png.getpixel((20, 30))[:3], (0, 0, 255))
        separate = await self.execute(
            "observe(app, 'a', (), (gap,), 'red')\nobserve(app, 'a', (), (other_gap,), 'blue')",
            reset_images=True,
        )
        self.assertEqual(sum(block["type"] == "image" for block in separate["content"]), 2)

    async def test_finished_attached_menu_image_is_superseded_but_unconfirmed_menu_is_kept(self):
        item = self.app._instance.members["b"]
        shown = {
            "id": ("session", item["surface"], "menu"),
            "host": "a",
            "state": "observed",
            "sources": ({key: item[key] for key in ("window", "surface", "instance")},),
        }
        self.runtime.task_namespace.update(
            shown=shown, ended={**shown, "state": "ended"}, unknown={**shown, "state": "unconfirmed"}
        )
        kept = await self.execute("compose(app, ('a', 'b'), (shown,))\nobserve(app, 'a', (unknown,))")
        self.assertEqual(sum(block["type"] == "image" for block in kept["content"]), 2)
        final = await self.execute("compose(app, ('a', 'b'), (shown,))\nobserve(app, 'a', (ended,))", reset_images=True)
        self.assertEqual(sum(block["type"] == "image" for block in final["content"]), 1)

    async def test_postwrite_owner_alias_image_updates_user_app_coordinates(self):
        await self.execute("old = observe(app, 'a')")
        first = self.app._image
        await self.execute("new = observe(alias, 'b')")
        second = self.alias._image
        self.assertIs(self.app._image, first)
        self.assertIs(self.app._instance.delivered_image, second)
        await self.click(self.app)
        self.assertEqual(self.last_target(), second.pieces[0].image.target)
        self.assertEqual(self.last_target().root_window, "b")
        # Selection from the delivered single-window observation can reuse exactly its PNG.
        b = window_scope(self.controller, self.app, ref(self.app, "b"))
        self.assertIs(WindowReferences.delivered_image(self.app._instance, b).png, second.png)
        self.assertEqual(WindowReferences.delivered_image(self.app._instance, b).pieces, second.pieces)

    async def test_old_alias_png_cannot_renew_or_replace_the_newer_delivery(self):
        await self.execute("old = observe(app, 'a')")
        await self.execute("new = observe(alias, 'a')")
        second = self.alias._image
        result = await self.execute("print_image(old.screenshot)", reset_images=True)
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn("stale", text)
        self.assertNotIn("Image point", text)
        self.assertIs(self.app._instance.delivered_image, second)
        with self.assertRaisesRegex(ComputerUseError, "not been delivered"):
            await self.click(self.app)
        await self.execute("print_image(new.screenshot)")
        await self.click(self.app)
        self.assertEqual(self.last_target(), second.pieces[0].image.target)

    def global_connection(self):
        fixture_directory = TemporaryDirectory()
        self.addCleanup(fixture_directory.cleanup)
        connection = PrimitiveConnection(
            Path(fixture_directory.name) / "wire.jsonl", extra_capabilities=("nativeGlobalWindowClickV1",)
        )
        self.addAsyncCleanup(connection.aclose)
        self.controller.port = ConnectionPort(connection, HostPolicy())
        return connection

    async def test_caption_reuses_published_instance_even_at_zero(self):
        selector = "instance:5FF60D0E-0EDC-487E-9F07-B110BA5DBDB7:0"
        references = self.controller.interfaces.references
        entry = ApplicationEntry("session", selector, "Editor", True)
        self.assertEqual(references.publish(entry), 0)
        references.publish(replace(entry, selector=selector[:-1] + "1"))
        references.publish(replace(entry, session="new-session"))
        computer = self.runtime.task_namespace["computer"]
        app = self.runtime.executor.call(computer.app, 0)
        adopt(self.controller, app, directory(surface("peer"), focus="peer", application=selector))
        window = ref(app, "peer")
        self.runtime.task_namespace["peer"] = window_scope(self.controller, app, window)
        result = await self.execute("picture = capture(peer, 'peer', (2301, 933))\nprint_image(picture.png)")
        image = next(block for block in result["content"] if block["type"] == "image")
        caption = image["_meta"]["computer-use"]["caption"]
        self.assertNotIn(selector, caption)
        self.assertIn(f"Coordinate target=computer.app(0) (window={window})", caption)
        click = next(line.removeprefix("App click: ") for line in caption.splitlines() if line.startswith("App click: "))
        self.assertEqual(click, "computer.app(0).click(at=p)")
        point = next(
            line.split(": ", 1)[1]
            for line in caption.splitlines()
            if line.startswith(f"Image point for window={window}:")
        )
        self.assertEqual(point, f"p = computer.app(0).point((x, y), window={window})")
        await self.execute(point.replace("(x, y)", "(100, 50)"))
        with patch.object(self.controller, "run", new=self.visual_pointer):
            await self.execute(click)
        self.write.arun.assert_awaited_once()
        self.assertEqual(self.last_target(), self.captures[0].pieces[0].image.target)
        sent = self.write.arun.call_args.args[0].intent.parameters
        self.assertAlmostEqual(sent["x"], 100 * 2301 / 1984)
        self.assertAlmostEqual(sent["y"], 50 * 933 / 804)

    async def test_unpublished_capture_caption_remains_reusable_when_reference_published_later(self):
        result = await self.execute("picture = capture(window, 'a')\nprint_image(picture.png)\npublish_text(app)")
        image = next(block for block in result["content"] if block["type"] == "image")
        caption = image["_meta"]["computer-use"]["caption"]
        self.assertIn("Coordinate target=computer.app('editor')", caption)
        self.assertIn("p = computer.app('editor').point((x, y)", caption)
        self.assertIn("App click: computer.app('editor').click(at=p)", caption)

    async def test_scaled_window_caption_point_is_reusable_for_explicit_global_click(self):
        connection = self.global_connection()
        self.runtime.task_namespace["computer"]._apps[("selector", "editor")] = self.app
        result = await self.execute("picture = capture(window, 'a', (2301, 933))\nprint_image(picture.png)")
        image = next(block for block in result["content"] if block["type"] == "image")
        caption = image["_meta"]["computer-use"]["caption"]
        self.assertIn("Displayed pixels from top-left (x right, y down).", caption)
        self.assertIn("App click: computer.app('editor').click(at=p)", caption)
        self.assertIn("Global click: computer.click(target=p)", caption)
        point_example = next(
            line.split(": ", 1)[1]
            for line in caption.splitlines()
            if line.startswith(f"Image point for window={ref(self.app, 'a')}:")
        )
        result = await self.execute(point_example.replace("(x, y)", "(100, 50)"))
        self.assertFalse(result.get("isError"), result)
        # Subsequent unrelated observations cannot relabel the retained point.
        await self.execute("observe(alias, 'b')")
        # A differently sized read of the same window does not change p's preview or its click.
        await self.execute("print_image(capture(window, 'a', (150, 100), 'black').png)")
        preview = await self.execute("p.preview()")
        (block,) = [b for b in preview["content"] if b["type"] == "image"]
        self.assertIn("2048x842", block["_meta"]["computer-use"]["caption"])
        with Image.open(BytesIO(base64.b64decode(block["data"]))) as png:
            self.assertEqual(png.size, (640, 351))
        corrected = await self.execute("p = p.at((105, 55))\np.preview()")
        (detail,) = [b for b in corrected["content"] if b["type"] == "image"]
        self.assertIn("2048x842", detail["_meta"]["computer-use"]["caption"])
        with Image.open(BytesIO(base64.b64decode(detail["data"]))) as pixels:
            self.assertEqual(pixels.getpixel((96 * 3, 25 + 48 * 3)), (255, 255, 255))
        result = await self.execute("computer.click(target=p)")
        self.assertFalse(result.get("isError"), result)
        self.assertEqual([method for method, _ in connection.requests], ["begin", "execute", "finish"])
        locator = connection.requests[0][1]["intent"]["parameters"]["windowPoint"]
        self.assertEqual(locator["target"]["capture"], "capture-0")
        self.assertAlmostEqual(locator["point"]["x"], 105 * 2301 / 1984)
        self.assertAlmostEqual(locator["point"]["y"], 55 * 933 / 804)

    async def test_window_read_preview_correction_and_click_share_one_pixel_space(self):
        for platform in ("macos", "windows", "linux"):
            with self.subTest(platform=platform):
                self.controller.port.connection.platform = platform
                self.controller.port.platform = platform
                facts = {**self.app._instance.directory, "platform": platform}
                adopt(self.controller, self.app, facts)
                await self._check_window_preview_coordinates()

    async def _check_window_preview_coordinates(self):
        start = len(self.captures)
        fill = "#20d850"

        def delivered_pixels(result):
            (block,) = [block for block in result["content"] if block["type"] == "image"]
            with Image.open(BytesIO(base64.b64decode(block["data"]))) as png:
                return png.convert("RGB")

        def screenshot(origin):
            return (
                f"picture = capture(window, 'a', (2301, 933), '#213850', {origin!r}, (1462, 481, {fill!r}))\n"
                "print_image(picture.png)"
            )

        async def click(request, _control):
            nonlocal fill
            at = request.intent.parameters
            if abs(at["x"] - 1462) <= 5 and abs(at["y"] - 481) <= 5:
                fill = "#345bdb"
            return "dispatched"

        ref_a = ref(self.app, "a")
        original = delivered_pixels(await self.execute(screenshot((-470, 73))))
        self.assertEqual(original.size, (2048, 842))
        # Choose the control using only the PNG bytes the model actually got.
        left, top, right, bottom = ImageChops.subtract(original.getchannel("G"), original.getchannel("R")).point(lambda g: 255 if g > 100 else 0).getbbox()
        x, y = (left + right) // 2, (top + bottom) // 2
        candidates = (
            (x - 26, f"app.point(({x - 26}, {y}), window={ref_a})"),
            (x, f"p.at(({x}, {y}))"),
        )
        for point_x, constructor in candidates:
            result = await self.execute(f"p = {constructor}\np.preview()")
            marked = delivered_pixels(result)
            self.assertEqual(marked.size, (640, 351))
            # Both candidates lie inside the image, at the centre of their respective 192 x 96 crops.
            cx, cy = 96 * 3, 25 + 48 * 3
            self.assertEqual(marked.getpixel((cx, cy)), original.getpixel((point_x, y)))
            self.assertEqual(marked.getpixel((cx + 7, cy)), (196, 33, 70))
            self.assertEqual(marked.getpixel((cx + (x - point_x) * 3, cy)), original.getpixel((x, y)))

        # Re-read after the same window moves. Both the retained target and the next read
        # stay in window-image pixels. Screen origin never participates in these coordinates.
        moved = delivered_pixels(await self.execute(screenshot((320, -115))))
        self.assertEqual(moved.size, original.size)
        self.assertEqual(moved.getpixel((x, y)), original.getpixel((x, y)))
        self.controller.port.calls.public_call = nullcontext
        self.controller.interfaces.write = self.write
        self.write.arun.reset_mock()
        self.write.arun.side_effect = click
        with patch(
            "computer_use.interaction.write.ui.pipeline.refresh_input_scope",
            AsyncMock(return_value=self.app._instance.directory),
        ):
            await self.execute("app.click(at=p)")
            await self.execute(f"q = app.point(({x}, {y}), window={ref_a})\napp.click(at=q)")
        for call, capture in zip(self.write.arun.await_args_list, self.captures[start:], strict=True):
            action = call.args[0]
            self.assertEqual(action.target.capture, capture.pieces[0].image.target.capture)
            self.assertAlmostEqual(action.intent.parameters["x"], x * 2301 / (original.width - 64))
            self.assertAlmostEqual(action.intent.parameters["y"], y * 933 / (original.height - 38))
        after_click = delivered_pixels(await self.execute(screenshot((320, -115))))
        self.assertEqual(after_click.size, original.size)
        self.assertEqual(after_click.getpixel((x, y)), (52, 91, 219))

    async def test_pending_sample_does_not_revoke_delivered_image_or_grant_new_coordinates(self):
        await self.execute("old = observe(app, 'a')")
        first = self.app._instance.delivered_image
        await self.execute("pending = capture(alias, 'b')\nclick(app)")
        self.assertIs(self.app._instance.delivered_image, first)
        self.assertEqual(self.last_target(), first.pieces[0].image.target)
        # Even explicit image output only commits when the tool call finishes.
        await self.execute("print_image(pending.png)\nclick(app)")
        self.assertEqual(self.last_target(), first.pieces[0].image.target)
        second = self.alias._image
        self.assertIs(self.app._instance.delivered_image, second)
        await self.click(self.app)
        self.assertEqual(self.last_target(), second.pieces[0].image.target)

    async def test_text_only_delivery_does_not_commit_an_unseen_image(self):
        await self.execute("pending = capture(alias, 'b')\ntext = publish_text(alias)\nprint(text)")
        self.assertIsNone(self.app._instance.delivered_image)
        with self.assertRaisesRegex(ComputerUseError, "no current image mapping"):
            await self.click(self.app)

    async def test_same_call_point_error_identifies_the_exact_newly_delivered_image(self):
        a = ref(self.app, "a")
        point = f"app.point((20, 30), window={a})"
        result = await self.runtime.execute(
            {
                "executionId": 1,
                "code": (
                    "from computer_use import ComputerUseError\n"
                    "observed = observe(window, 'a')\n"
                    "try:\n"
                    f"    {point}\n"
                    "except ComputerUseError as error:\n"
                    "    assert error.code == 'snapshot_expired' and error.effect == 'none'\n"
                    "    raise"
                ),
            }
        )
        self.assertTrue(result.get("isError"), result)
        image = next(block for block in result["content"] if block["type"] == "image")
        self.assertIn(f"Image point for window={a}:", image["_meta"]["computer-use"]["caption"])
        self.assertEqual(
            result["content"][-1]["text"],
            "ComputerUseError: this UI has no current image mapping\nEffect: none\n"
            f"Use the attached image (Image 1.1, Window {a}) in the next computer_use call.",
        )
        self.write.arun.assert_not_awaited()
        await self.execute(f"p = {point}")

    async def test_same_call_point_error_does_not_label_other_or_unpublished_pixels(self):
        a = ref(self.app, "a")
        point = f"app.point((20, 30), window={a})"
        stale_after_point = (
            f"observe(window, 'a')\ntry:\n    {point}\nexcept Exception:\n    window._image.expired = True\n    raise"
        )
        for code, has_image in (
            (f"observe(alias, 'b')\n{point}", True),
            (f"capture(window, 'a')\n{point}", False),
            (stale_after_point, True),
            (f"observe(window, 'a')\ncapture(window, 'a')\n{point}", True),
        ):
            with self.subTest(code=code):
                result = await self.runtime.execute({"executionId": len(self.events) + 1, "code": code})
                self.assertTrue(result.get("isError"), result)
                self.assertEqual(any(block["type"] == "image" for block in result["content"]), has_image)
                self.assertEqual(
                    result["content"][-1]["text"],
                    "ComputerUseError: this UI has no current image mapping\nEffect: none",
                )
        self.write.arun.assert_not_awaited()

    async def test_same_call_point_miss_names_new_fixed_window_image_without_using_it(self):
        await self.execute("combined = compose(app, ('a', 'b'))")
        b = ref(self.app, "b")
        point = f"app.point((20, 30), window={b})"
        # A fresh image of another window cannot help this fixed-window point.
        other = await self.runtime.execute({"executionId": 2, "code": f"observe(window, 'a')\n{point}"})
        self.assertTrue(other.get("isError"), other)
        self.assertNotIn("Use the attached image", other["content"][-1]["text"])

        hidden = await self.runtime.execute({"executionId": 3, "code": f"capture(scope({b}), 'b')\n{point}"})
        self.assertTrue(hidden.get("isError"), hidden)
        self.assertNotIn("Use the attached image", hidden["content"][-1]["text"])

        result = await self.runtime.execute(
            {"executionId": 4, "code": (f"observed = observe(scope({b}), 'b')\n{point}")}
        )
        self.assertTrue(result.get("isError"), result)
        (image,) = [block for block in result["content"] if block["type"] == "image"]
        image_id = image["_meta"]["computer-use"]["imageId"]
        error = result["content"][-1]["text"]
        self.assertIn("Effect: none", error)
        self.assertIn(f"Use the attached image (Image {image_id}, Window {b}) in the next computer_use call.", error)
        self.write.arun.assert_not_awaited()

        await self.execute(f"p = {point}")
        await self.click(window_scope(self.controller, self.app, b), (20, 30))
        self.assertEqual(self.last_target(), self.captures[-1].pieces[0].image.target)

    async def test_two_high_detail_window_prints_share_the_response_budget(self):
        await self._check_noisy_window_delivery(members=False)

    async def test_independent_window_members_share_the_response_budget(self):
        await self._check_noisy_window_delivery(members=True)

    async def _check_noisy_window_delivery(self, *, members):
        size = (1000, 1000)
        capture = self.capture
        references = [ref(self.app, key) for key in ("a", "b")]

        def noisy(ui, key):
            return capture(ui, key, size, noise_seed=("a", "b").index(key))

        if members:
            self.controller.port.platform = self.controller.port.connection.platform = "windows"
            adopt(self.controller, self.app, {**self.app._instance.directory, "platform": "windows"})
            code = "state = compose(app, ('a', 'b'))\nprint_image(state.screenshot)"
        else:
            self.runtime.task_namespace["noisy"] = lambda ui, key: self.runtime.executor.call(noisy, ui, key)
            code = (f"a = noisy(scope({references[0]}), 'a')\nb = noisy(scope({references[1]}), 'b')\n"
                    f"print_image(a.png)\ncopy = noisy(scope({references[0]}), 'a')\n"
                    "print_image(copy.png)\nprint_image(b.png)\nprint_image(b.png)")
        with patch.object(self, "capture", noisy):
            result = await self.runtime.execute({"executionId": 1, "code": "print('x' * 120_000)\n" + code})
        text = [block["text"][-500:] for block in result["content"] if block["type"] == "text"]
        images = [block for block in result["content"] if block["type"] == "image"]
        self.assertEqual(len(images), 2, text)
        self.assertFalse(result.get("isError"), text)
        self.assertLessEqual(sum(len(utf8(dumps(block))) for block in result["content"]), OutputBuffer.BYTE_LIMIT)
        for index, (block, window_ref) in enumerate(zip(images, references, strict=True)):
            with Image.open(BytesIO(base64.b64decode(block["data"]))) as shown:
                width, height = shown.size
            caption = block["_meta"]["computer-use"]["caption"]
            self.assertIn(f"{width}x{height}", caption)
            self.assertIn(f"window={window_ref}", caption)
            point = ((width - 64) // 3, (height - 38) // 2)
            await self.click(window_scope(self.controller, self.app, window_ref), point)
            sent = self.write.arun.call_args.args[0]
            expected_capture = 2 if not members and index == 0 else index
            self.assertEqual(sent.target.capture, f"capture-{expected_capture}")
            self.assertAlmostEqual(sent.intent.parameters["x"], point[0] * size[0] / (width - 64))
            self.assertAlmostEqual(sent.intent.parameters["y"], point[1] * size[1] / (height - 38))

    async def test_image_only_alias_delivery_keeps_its_exact_mcp_scale_and_native_target(self):
        result = await self.execute("large = capture(alias, 'b', (3968, 1238))\nprint_image(large.png)")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn(f"Window reference: {ref(self.app, 'b')}", text)
        self.assertNotIn("Window reference: unknown", text)
        image = self.alias._image
        self.assertIs(self.app._instance.delivered_image, image)
        self.assertEqual(image.delivered_coordinates.delivered_size, (2048, 657))
        await self.click(self.app)
        request = self.write.arun.call_args.args[0]
        self.assertEqual(request.target, image.pieces[0].image.target)
        self.assertEqual(request.intent.parameters["x"], 40)
        self.assertEqual(request.intent.parameters["y"], 60)

    async def test_fixed_window_image_survives_other_app_alias_deliveries(self):
        await self.execute("fixed = observe(window, 'a')")
        fixed = WindowReferences.delivered_image(self.app._instance, self.window)
        await self.execute("new = observe(alias, 'b')")
        self.assertIs(WindowReferences.delivered_image(self.app._instance, self.window), fixed)
        await self.click(self.window)
        self.assertEqual(self.last_target(), fixed.pieces[0].image.target)
        second = self.alias._image
        await self.execute("print_image(fixed.screenshot)")
        self.assertIs(self.app._instance.delivered_image, second)
        await self.click(self.app)
        self.assertEqual(self.last_target(), second.pieces[0].image.target)

    async def test_older_independent_popup_output_keeps_exact_mapping_without_replacing_app_canvas(self):
        await self.execute("popup = capture(alias, 'b')\nparent = observe(app, 'a')")
        parent = self.app._instance.delivered_image
        popup = self.alias._image
        result = await self.execute("print_image(popup.png)", reset_images=True)
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertNotIn("stale", text)
        self.assertIn(f"computer.app('editor').point((x, y), window={ref(self.app, 'b')})", text)
        self.assertNotIn("Coordinate target=computer.app(", text)
        self.assertIs(self.app._instance.delivered_image, parent)
        b = window_scope(self.controller, self.app, ref(self.app, "b"))
        await self.click(b)
        self.assertEqual(self.last_target(), popup.pieces[0].image.target)
        # Re-delivering B must not authorize unseen A in the reset model epoch.
        with self.assertRaisesRegex(ComputerUseError, "not been delivered"):
            await self.click(self.app)

    async def test_independent_windows_use_the_delivered_local_pixels_and_preserve_capture_order(self):
        adopt(self.controller, self.app, {**self.app._instance.directory, "platform": "windows"})
        with patch(
            "computer_use_mcp.runtime.prepare_image", side_effect=lambda png: prepare_image(png, max_dimension=50)
        ):
            result = await self.execute("both = compose(app, ('a', 'b'))")
        captions = [b["_meta"]["computer-use"]["caption"] for b in result["content"] if b["type"] == "image"]
        self.assertEqual(len(captions), 2)
        canvas = self.captures[-1]
        self.assertEqual(self.app._instance.image_generation, canvas.generation)
        for key, source, caption in zip(("a", "b"), canvas.pieces, captions):
            with self.subTest(window=key):
                number = ref(self.app, key)
                self.assertIn("Image: window 50x40 px", caption)
                self.assertIn(f"Window reference: {number}", caption)
                ui = window_scope(self.controller, self.app, number)
                view = WindowReferences.delivered_image(self.app._instance, ui)
                self.assertEqual(view.generation, canvas.generation)
                await self.click(ui, (10, 15))
                self.assertEqual(self.last_target(), source.image.target)
                parameters = self.write.arun.call_args.args[0].intent.parameters
                self.assertEqual((parameters["x"], parameters["y"]), (20, 30))
                with self.assertRaises(ComputerUseError):
                    await self.click(ui, (60, 15))
        self.assertEqual(self.write.arun.await_count, 2)

    async def test_late_independent_images_do_not_replace_a_more_recent_window(self):
        adopt(self.controller, self.app, {**self.app._instance.directory, "platform": "windows"})
        await self.execute("both = compose(app, ('a', 'b'))")
        old = self.captures[-1]
        await self.execute("fresh = observe(window, 'a', (), (), 'red')")
        latest = self.captures[-1]
        await self.execute("print_image(both.screenshot)")
        await self.click(self.window, (20, 30))
        self.assertEqual(self.last_target(), latest.pieces[0].image.target)
        await self.click(window_scope(self.controller, self.app, ref(self.app, "b")), (20, 30))
        self.assertEqual(self.last_target(), old.pieces[1].image.target)

    async def test_composite_delivery_bootstraps_inline_window_with_whole_canvas_pixels(self):
        await self.execute("old = observe(window, 'a')")
        old = WindowReferences.delivered_image(self.app._instance, self.window)
        await self.execute("combined = compose(app, ('a', 'b'))")
        canvas = self.app._image
        self.assertIsNot(WindowReferences.delivered_image(self.app._instance, self.window), old)
        self.assertIs(WindowReferences.delivered_image(self.app._instance, self.window).png, canvas.png)
        b = window_scope(self.controller, self.app, ref(self.app, "b"))
        self.assertIs(WindowReferences.delivered_image(self.app._instance, b).png, canvas.png)
        await self.click(b, (140, 30))
        self.assertEqual(self.last_target(), canvas.pieces[1].image.target)
        self.assertEqual(self.write.arun.call_args.args[0].intent.parameters["x"], 20)
        with self.assertRaisesRegex(ComputerUseError, "outside the selected window's captured scope"):
            await self.click(b, (20, 30))
        with self.assertRaisesRegex(ComputerUseError, "outside the selected window's captured scope"):
            await self.click(self.window, (140, 30))
        with self.assertRaisesRegex(ComputerUseError, "gap outside"):
            await self.click(b, (110, 30))
        await self.execute(f"click(scope({ref(self.app, 'b')}), (140, 30))")
        self.assertEqual(self.last_target(), canvas.pieces[1].image.target)

    async def test_composite_bounds_use_the_delivered_image_size(self):
        with patch(
            "computer_use_mcp.runtime.prepare_image", side_effect=lambda png: prepare_image(png, max_dimension=110)
        ):
            result = await self.execute("combined = compose(app, ('a', 'b'))")
        (caption,) = [
            block["_meta"]["computer-use"]["caption"] for block in result["content"] if block["type"] == "image"
        ]
        a, b = ref(self.app, "a"), ref(self.app, "b")
        self.assertIn("Image: window 110x54 px", caption)
        self.assertIn(f"Window {a} bounds (0, 0) to (20, 15).", caption)
        self.assertIn(f"Window {b} bounds (26, 0) to (45, 15).", caption)
        await self.click(window_scope(self.controller, self.app, b), (26, 15))
        self.assertEqual(self.last_target().root_window, "b")
        self.assertAlmostEqual(self.write.arun.call_args.args[0].intent.parameters["x"], 26 * 220 / 46 - 120)

    async def test_standalone_chooser_and_parent_canvas_only_advertise_the_actual_window_point(self):
        adopt(self.controller, self.app, directory(surface("a"), surface("b", parent="a"), focus="b"))

        def chooser():
            image = self.capture(self.app, "b", (750, 610), "red", (235, 99))
            return publish(self.controller, self.app, "Save As chooser", image.png)

        def parent_canvas():
            document = self.capture(self.window, "a", (1220, 748), "white", (0, 30)).pieces[0].image
            panel = self.capture(self.window, "b", (750, 610), "red", (235, 99)).pieces[0].image
            parts = [WindowPart(image.target, image=image) for image in (document, panel)]
            canvas, _ = InterfaceImagePipeline(self.controller).run(self.window, parts)
            return publish(self.controller, self.window, "Document and chooser", canvas.png)

        self.runtime.task_namespace.update(
            chooser=lambda: self.runtime.executor.call(chooser),
            parent_canvas=lambda: self.runtime.executor.call(parent_canvas),
        )
        result = await self.execute("standalone = chooser()\ncombined = parent_canvas()")
        images = [block["_meta"]["computer-use"] for block in result["content"] if block["type"] == "image"]
        standalone, combined = [item["caption"] for item in images]
        target = ref(self.app, "b")
        self.assertIn("814x648", standalone)
        self.assertIn(f"Window reference: {target}", standalone)
        self.assertNotEqual(images[0]["imageId"], images[1]["imageId"])
        self.assertNotIn(f"Image point for window={target}:", standalone)
        self.assertNotIn("Coordinate target=", standalone)
        superseded = f"Window {target} coordinates superseded. Use Image {images[1]['imageId']} pixels."
        self.assertIn(superseded, standalone)
        self.assertIn("1284x786", combined)
        self.assertIn(f"Image point for window={target}:", combined)
        self.assertNotIn("superseded", combined)
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn(superseded, text)
        self.assertEqual(text.count(f"Image point for window={target}:"), 1)

        panel = window_scope(self.controller, self.app, target)
        point_error = await self.runtime.execute(
            {
                "executionId": len(self.events) + 1,
                "code": (
                    "from computer_use import ComputerUseError\n"
                    "try:\n"
                    f"    app.point((195, 164), window={target})\n"
                    "except ComputerUseError as error:\n"
                    "    assert error.code == 'invalid_request' and error.effect == 'none'\n"
                    "    raise"
                ),
            }
        )
        self.assertTrue(point_error.get("isError"))
        # The refusal has to carry the way out: the model sees this text inside
        # its own python, where no wrapper can annotate it, and the v23 traces
        # show a bare refusal sending it to desktop coordinates for 100+ clicks.
        text = point_error["content"][-1]["text"]
        self.assertTrue(text.startswith(
            "ComputerUseError: the point is outside the selected window's captured scope"))
        self.assertIn("Read the window again", text)
        self.assertTrue(text.endswith("Effect: none"))
        self.write.arun.assert_not_awaited()
        with self.assertRaisesRegex(ComputerUseError, "outside the selected window's captured scope"):
            await self.click(panel, (195, 164))
        await self.click(panel, (430, 233))
        request = self.write.arun.call_args.args[0]
        self.assertEqual(request.target.capture, "capture-2")
        self.assertEqual((request.intent.parameters["x"], request.intent.parameters["y"]), (195, 164))

        streamed = [event["output"] for event in self.events if "output" in event]
        image_captions = [block["_meta"]["computer-use"]["caption"] for block in streamed if block["type"] == "image"]
        self.assertEqual(len(image_captions), 2)
        self.assertTrue(all("Image point" not in caption for caption in image_captions))
        self.assertTrue(all("superseded" not in caption for caption in image_captions))

    async def test_same_response_keeps_distinct_window_hint_on_earlier_canvas(self):
        result = await self.execute("combined = compose(app, ('a', 'b'))\nlatest = observe(window, 'a')")
        captions = [
            block["_meta"]["computer-use"]["caption"] for block in result["content"] if block["type"] == "image"
        ]
        self.assertTrue(all(
            m.get("observationScope") and not m.get("superseded")
            for m in (b["_meta"]["computer-use"] for b in result["content"] if b["type"] == "image")
        ))
        old, latest = captions
        a, b = ref(self.app, "a"), ref(self.app, "b")
        self.assertNotIn(f"Image point for window={a}:", old)
        self.assertIn(f"Image point for window={b}:", old)
        self.assertIn(f"Window {a} coordinates superseded.", old)
        self.assertNotIn(f"Window {b} coordinates superseded.", old)
        self.assertNotIn(f"Window {a} bounds", old)
        self.assertIn(f"Window {b} bounds (120, 0) to (219, 79).", old)
        self.assertNotIn("Coordinate target=", old)
        self.assertIn(f"Image point for window={a}:", latest)
        self.assertNotIn(" bounds ", latest)
        await self.click(window_scope(self.controller, self.app, b), (140, 30))
        self.assertEqual(self.last_target().root_window, "b")
        await self.click(self.window)
        self.assertEqual(self.last_target().capture, self.captures[-1].pieces[0].image.target.capture)

    async def test_older_reprint_after_live_capture_cannot_replace_the_current_frame_for_comparison(self):
        first = await self.execute("old = capture(app, 'a', (100, 80), 'red')\nprint_image(old.png)")
        scope = first["content"][-1]["_meta"]["computer-use"]["observationScope"]
        result = await self.execute(
            "current = capture(alias, 'a', (100, 80), 'blue')\nprint_image(current.png)\nprint_image(old.png)"
        )
        live, old = [b["_meta"]["computer-use"] for b in result["content"] if b["type"] == "image"]
        self.assertEqual(live["observationScope"], scope)
        self.assertIn("superseded", old["caption"])
        self.assertEqual(old["observationScope"], scope)
        self.assertTrue(old["superseded"])
        self.assertNotIn("superseded", live)
        await self.click(self.window)
        self.assertEqual(self.last_target().capture, "capture-1")

    async def test_coordinate_hints_follow_capture_generation_even_when_printed_in_reverse(self):
        result = await self.execute(
            "earlier = capture(app, 'a', (100, 80), 'red')\n"
            "later = capture(alias, 'a', (120, 90), 'white')\n"
            "print_image(later.png)\nprint_image(earlier.png)"
        )
        captions = [
            block["_meta"]["computer-use"]["caption"] for block in result["content"] if block["type"] == "image"
        ]
        later, earlier = captions
        self.assertIn("184x128", later)
        self.assertIn("Image point for window=", later)
        self.assertIn("164x118", earlier)
        self.assertNotIn("Image point", earlier)
        await self.click(self.window)
        self.assertEqual(self.last_target().capture, "capture-1")

    async def test_delayed_composite_retains_only_members_without_a_newer_delivered_image(self):
        # Automatic observation sampled a parent and popup before a later
        # explicit parent read. Emitting that composite later cannot roll the
        # parent back, but the independent popup must remain actionable.
        await self.execute("old = compose(app, ('a', 'b'))")
        composite = self.app._image
        await self.execute("new = observe(window, 'a')")
        current_parent = WindowReferences.delivered_image(self.app._instance, self.window)
        result = await self.execute("print_image(old.screenshot)")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        expected = f"Image point for window={ref(self.app, 'b')}: p = computer.app('editor').point((x, y), window={ref(self.app, 'b')})"
        self.assertIn(expected, text)
        self.assertNotIn("Coordinate target=computer.app(", text)
        self.assertIs(WindowReferences.delivered_image(self.app._instance, self.window), current_parent)
        await self.click(self.window)
        self.assertEqual(self.last_target(), current_parent.pieces[0].image.target)
        await self.click(window_scope(self.controller, self.app, ref(self.app, "b")), (140, 30))
        self.assertEqual(self.last_target(), composite.pieces[1].image.target)

    async def test_window_recreation_keeps_current_canvas_after_temporary_observer_dies(self):
        await self.execute("combined = compose(app, ('a', 'b'))")
        canvas = self.app._image
        source = weakref.ref(canvas)
        b = window_scope(self.controller, self.app, ref(self.app, "b"))
        handle = weakref.ref(b)
        del b
        gc.collect()
        self.assertIsNone(handle())
        self.app._image = None
        self.app._instance.delivered_image = None
        self.captures.clear()
        del canvas
        gc.collect()
        self.assertIsNotNone(source())
        canvas = source()
        b = window_scope(self.controller, self.app, ref(self.app, "b"))
        self.assertIs(WindowReferences.delivered_image(self.app._instance, b).png, canvas.png)
        await self.click(b, (140, 30))
        self.assertEqual(self.last_target(), canvas.pieces[1].image.target)

    async def test_pending_fixed_window_sample_does_not_change_delivered_pointer_mapping(self):
        await self.execute("old = observe(window, 'a')")
        old = WindowReferences.delivered_image(self.app._instance, self.window)
        await self.execute("pending = capture(window, 'a', (200, 160))\nclick(window)")
        self.assertEqual(self.last_target(), old.pieces[0].image.target)
        await self.execute("print_image(pending.png)\nclick(window)")
        self.assertEqual(self.last_target(), old.pieces[0].image.target)
        await self.click(self.window)
        self.assertEqual(
            self.last_target(), WindowReferences.delivered_image(self.app._instance, self.window).pieces[0].image.target
        )
        self.assertNotEqual(self.last_target(), old.pieces[0].image.target)

    async def test_native_retention_tracks_delivered_and_latest_pending_exact_captures(self):
        await self.execute("old = observe(window, 'a')")
        delivered = WindowReferences.delivered_image(self.app._instance, self.window).pieces[0].image.target.capture
        await self.execute("pending = capture(window, 'a', (200, 160))")
        pending = self.window._image.pieces[0].image.target.capture
        self.assertEqual(self.controller.port.capture_references, frozenset((delivered, pending)))
        await self.execute("print_image(pending.png)")
        self.assertEqual(self.controller.port.capture_references, frozenset((pending,)))

    async def test_cross_app_retention_reaches_the_real_capture_port_for_one_hundred_other_images(self):
        connection, wire = self.controller.transport, []
        connection.protocol_version = 6
        connection.capabilities = ("nativeCaptureRetention",)

        async def capture_request(method, parameters, options):
            self.assertEqual(method, "capture")
            decoded = decode_capture_request(parameters)
            wire.append(decoded)
            target, token = decoded["target"], f"wire-{len(wire)}"
            buffer = BytesIO()
            with Image.new("RGB", (100, 80), "red" if target["rootWindow"] == "a" else "blue") as image:
                image.save(buffer, format="PNG")
            png = decode_capture(
                {
                    "id": token,
                    "kind": "window",
                    "scope": target["surface"],
                    "startedAt": 1,
                    "completedAt": 2,
                    "width": 100,
                    "height": 80,
                    "png": base64.b64encode(buffer.getvalue()).decode(),
                },
                "window",
            )
            return {"kind": "capture", "binding": target, "image": png}

        connection.request = AsyncMock(side_effect=capture_request)
        port = self.controller.port = ConnectionPort(connection, HostPolicy())
        port._operations["read"] = (connection.session_identity, "read", None)
        other = App(
            self.controller,
            {
                "selector": "other",
                "_nativeState": AppState("other", running=RunningApplication("other", "Other", "session")),
            },
            _internal=True,
        )
        adopt(self.controller, other, directory(surface("c", scope="other"), application="other", focus="c"))

        async def wire_read(ui, key):
            member = ui._instance.members[key]
            target = Binding("session", member["instance"], key, member["surface"])
            captured = await port.capture("read", target, 1024, 500)
            original = WindowImage(
                replace(target, capture=capture_metadata(captured["image"])["id"]),
                captured["image"],
                {},
                {"nativeSpace": "screen", "toNative": (1, 0, 0, 1, 0, 0)},
            )
            canvas, _ = InterfaceImagePipeline(self.controller).run(ui, [WindowPart(target, image=original)])
            ui._image, ui._context = canvas, key
            return publish(self.controller, ui, "Captured " + key, canvas.png)

        self.runtime.task_namespace.update(
            other=other,
            wire_read=lambda ui, key: self.runtime.executor.run(lambda: wire_read(ui, key)),
        )
        await self.execute("first = wire_read(app, 'a')")
        original = self.app._instance.delivered_image.pieces[0].image.target
        self.assertEqual(wire[0]["retainedCaptures"], [])
        for index in range(100):
            await self.execute("wire_read(other, 'c')")
            expected = {original.capture} | ({f"wire-{index + 1}"} if index else set())
            self.assertEqual(set(wire[-1]["retainedCaptures"]), expected)
        self.assertEqual(connection.request.await_count, 101)
        self.assertFalse(hasattr(connection, "capture_references"), "retention has one I/O owner, no shadow writes")
        await self.click(self.window)
        self.assertEqual(self.last_target(), original)

    async def test_repeated_explicit_and_automatic_image_outputs_share_one_exact_picture(self):
        result = await self.execute(
            "state = observe(window, 'a')\nprint_image(state.screenshot)\nprint_image(state.screenshot)\nprint(state)"
        )
        self.assertEqual(sum(block["type"] == "image" for block in result["content"]), 1)
        self.assertEqual(sum("Image point" in block.get("text", "") for block in result["content"]), 1)
        await self.click(self.window)
        self.assertEqual(
            self.last_target(), WindowReferences.delivered_image(self.app._instance, self.window).pieces[0].image.target
        )

    async def test_identical_pixels_keep_distinct_sampled_window_states_but_ignore_capture_times(self):
        for name, time, foreground in (("first", 1, True), ("same", 1.5, True), ("last", 2, False)):
            state = {"sampledAt": time, "onScreen": True, "ownerForeground": foreground}
            self.runtime.task_namespace[name] = self.capture(self.app, "a", windowState=state).png
        result = await self.execute("print_image(first)\nprint_image(same)\nprint_image(last)")
        text = "\n".join(b["text"] for b in result["content"] if b["type"] == "text")
        self.assertEqual(text.count("ownerForeground=true"), 1)
        self.assertEqual(text.count("ownerForeground=false"), 1)
        self.assertEqual(sum(b["type"] == "image" for b in result["content"]), 2)
        self.assertIs(self.app._instance.delivered_image, self.captures[-1])

    async def test_distinct_capture_notes_survive_the_budget_without_early_acknowledgement(self):
        self.runtime.task_namespace["first"] = self.capture(self.app, "a").png
        self.runtime.task_namespace["last"] = self.capture(self.app, "a", stopReasons=["partial pixels"]).png
        code = f'print("x" * {OutputBuffer.TEXT_LIMIT - 500})\nprint_image(first)\nprint_image(last)'
        result = await self.execute(code)
        text = "\n".join(b["text"] for b in result["content"] if b["type"] == "text")
        self.assertIn("print_image(captured_image_1)", text[-180:])
        self.assertIs(self.app._instance.delivered_image, self.captures[0])
        delivered = await self.execute("print_image(captured_image_1)")
        self.assertIn("partial pixels", delivered["content"][0]["text"])
        self.assertIs(self.app._instance.delivered_image, self.captures[1])

    async def test_identical_same_window_pixels_acknowledge_new_native_capture_once_each(self):
        result = await self.execute(
            "first = capture(app, 'a')\nprint_image(first.png)\nsecond = capture(alias, 'a')\nprint_image(second.png)"
        )
        self.assertEqual(sum(block["type"] == "image" for block in result["content"]), 1)
        self.assertIs(self.app._instance.delivered_image, self.alias._image)
        await self.click(self.window)
        self.assertEqual(self.last_target(), self.alias._image.pieces[0].image.target)
        self.assertNotEqual(self.last_target(), self.captures[-2].pieces[0].image.target)
        outputs = [
            event["diagnostic"] for event in self.events if event.get("diagnostic", {}).get("kind") == "image_output"
        ]
        self.assertEqual([event["coalesced"] for event in outputs], [False, True])
        self.assertEqual(len({event["capture"]["id"] for event in outputs}), 2)

    async def test_each_independent_window_keeps_a_delivery_route_under_caption_pressure(self):
        adopt(self.controller, self.app, {**self.app._instance.directory, "platform": "windows"})
        # The first caption fits in isolation, but not alongside a second
        # image continuation. Preserve a previously assigned script name.
        with patch.object(OutputBuffer, "TEXT_LIMIT", 402):
            result = await self.execute("captured_image_1 = 'local'\no = compose(app, ('a', 'b'))")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn("Composite", text)
        self.assertIn("print_image(captured_image_2)", text)
        self.assertIn("print_image(captured_image_3)", text)
        self.assertEqual(self.runtime.task_namespace["captured_image_1"], "local")
        for key, index in (("a", 2), ("b", 3)):
            ui = window_scope(self.controller, self.app, ref(self.app, key))
            self.assertIsNone(WindowReferences.delivered_image(self.app._instance, ui))
            reply = await self.execute(f"print_image(captured_image_{index})")
            self.assertEqual(sum(block["type"] == "image" for block in reply["content"]), 1)
            await self.click(ui)
            self.assertEqual(self.last_target().root_window, key)

    async def test_identical_pixels_in_independent_windows_keep_separate_coordinate_domains(self):
        result = await self.execute(
            "first = capture(app, 'a')\nprint_image(first.png)\n"
            "second = capture(alias, 'b', (100, 80), 'white')\nprint_image(second.png)"
        )
        self.assertEqual(sum(block["type"] == "image" for block in result["content"]), 2)
        self.assertEqual(self.captures[-2].png, self.captures[-1].png)
        await self.click(self.window)
        self.assertEqual(self.last_target().root_window, "a")
        await self.click(window_scope(self.controller, self.app, ref(self.app, "b")))
        self.assertEqual(self.last_target().root_window, "b")

    async def test_image_labels_count_pictures_separately_from_exact_source_callbacks(self):
        result = await self.execute(
            "first = capture(app, 'a')\nprint_image(first.png)\n"
            "second = capture(alias, 'a')\nprint_image(second.png)\n"
            "third = capture(alias, 'b', (100, 80), 'white')\nprint_image(third.png)"
        )
        images = [block for block in result["content"] if block["type"] == "image"]
        metadata = [block["_meta"]["computer-use"] for block in images]
        self.assertEqual(len(images), 2)
        self.assertEqual([item["imageId"].rsplit(".", 1)[1] for item in metadata], ["1", "2"])
        for item, key in zip(metadata, ("a", "b")):
            self.assertIn(f"computer.app('editor').point((x, y), window={ref(self.app, key)})", item["caption"])
        outputs = [
            event["diagnostic"] for event in self.events if event.get("diagnostic", {}).get("kind") == "image_output"
        ]
        self.assertEqual([event["coalesced"] for event in outputs], [False, True, False])
        self.assertEqual(len({event["capture"]["id"] for event in outputs}), 3)

    async def test_historical_note_is_shared_only_with_the_matching_published_observation(self):
        from computer_use.interaction.read.presentation.content import render_text, text
        from computer_use.interaction.read.presentation.document import DisplayDocument

        def show(mode):
            part = self.source_part("a", "history-" + mode, "red")
            part.source = SimpleNamespace(scope_confirmed=False, source_directory=self.app._instance.directory)
            canvas, notes = InterfaceImagePipeline(self.controller).run(self.app, [part])
            self.captures.append(canvas)
            if mode == "ui":
                notes[:-1] = [text(render_text(note)) for note in notes[:-1]]
            elif mode == "script":
                self.runtime.print(render_text(notes.pop(0)))
            elif mode == "different":
                notes[-1] = replace(notes[-1], values=(replace(notes[-1].values[0]),))
            elif mode == "deferred":
                notes.insert(0, text("x" * 5000))
            return publish(self.controller, self.app, DisplayDocument(tuple(notes)), canvas.png)

        self.runtime.task_namespace["show"] = lambda mode: self.runtime.executor.call(show, mode)
        instruction = "Read the current window again"
        for mode in ("paired", "ui", "script", "different", "deferred", "standalone"):
            with self.subTest(mode=mode), patch.object(OutputBuffer, "TEXT_LIMIT", 2400):
                command = "print_image(o.screenshot)" if mode == "standalone" else f"o = show('{mode}')"
                result = await self.execute(command)
                parts = result["content"]
                index = next(i for i, block in enumerate(parts) if block["type"] == "image")
                self.assertEqual(parts[index]["_meta"]["computer-use"]["caption"].count(instruction), 1)
                self.assertEqual(parts[index - 1]["text"].count(instruction), int(mode != "paired"))
                body = "\n".join(block["text"] for block in parts[: index - 1] if block["type"] == "text")
                self.assertEqual(body.count(instruction), int(mode in ("paired", "ui", "script", "different")))

    def unconfirmed_a(self, color="red"):
        part = self.source_part("a", "history-a", color)
        part.source = SimpleNamespace(scope_confirmed=False, source_directory=self.app._instance.directory)
        canvas, _ = InterfaceImagePipeline(self.controller).run(self.app, [part])
        self.runtime.task_namespace["history"] = canvas
        return canvas

    async def test_unconfirmed_delivery_cannot_fall_back_to_previous_pixels_for_new_points(self):
        number = ref(self.app, "a")
        await self.execute("old = observe(window, 'a')")
        original = self.window._image.pieces[0].image.target
        await self.execute(f"saved = app.point((20, 30), window={number})")
        canvas = self.unconfirmed_a()
        # Sampling or omitting the image alone cannot displace delivered coordinates.
        await self.click(self.window)
        self.assertEqual(self.last_target(), original)
        result = await self.execute("print_image(history.png)")
        image = next(block for block in result["content"] if block["type"] == "image")
        self.assertIsNone(canvas.delivered)
        for view in (self.app, self.window):
            with self.subTest(anchor=view._anchor), self.assertRaisesRegex(ComputerUseError, "no current image mapping"):
                await self.click(view)
        self.assertIn("Read the current window again", image["_meta"]["computer-use"]["caption"])
        self.window._image = canvas
        self.assertIsNone(WindowReferences.delivered_image(self.app._instance, self.window))
        await self.execute("print_image(old.screenshot)")
        for scope in ("", f", window={number}"):
            result = await self.runtime.execute(
                {"executionId": len(self.events) + 1, "code": f"app.point((20, 30){scope})"}
            )
            self.assertTrue(result.get("isError"))
            self.assertIn("no current image mapping", result["content"][-1]["text"])

        # A previously bound point still names its original pixels and native capture.
        self.assertIn(original.capture, self.controller.port.capture_references)
        self.controller.port.calls.public_call = nullcontext
        self.controller.interfaces.write = self.write
        with patch(
            "computer_use.interaction.write.ui.pipeline.refresh_input_scope",
            AsyncMock(return_value=self.app._instance.directory),
        ):
            await self.execute("app.click(at=saved)")
        self.assertEqual(self.last_target(), original)
        await self.execute("new = observe(alias, 'a')")
        await self.click(self.window)
        self.assertEqual(self.last_target(), self.alias._image.pieces[0].image.target)

    async def test_unconfirmed_delivery_does_not_replace_a_newer_or_different_window_map(self):
        await self.execute("old = observe(window, 'a')\npeer = observe(alias, 'b')")
        peer = self.alias._image.pieces[0].image.target
        self.unconfirmed_a()
        await self.execute("print_image(history.png)")
        await self.click(self.app)
        self.assertEqual(self.last_target(), peer)
        with self.assertRaisesRegex(ComputerUseError, "no current image mapping"):
            await self.click(self.window)
        self.unconfirmed_a("blue")
        await self.execute("pending = capture(alias, 'a')\nprint_image(history.png)")
        state = self.app._instance
        self.assertIs(state.sampled_window_images[WindowIdentity.of(state.members["a"])], self.alias._image)
        await self.execute("print_image(pending.png)\nprint_image(history.png)")
        for view in (self.app, self.window):
            await self.click(view)
            self.assertEqual(self.last_target(), self.alias._image.pieces[0].image.target)

    async def test_delayed_composite_cannot_republish_unconfirmed_member_through_app_default(self):
        a = self.source_part("a", "older-a", "white")
        b = self.source_part("b", "older-b", "black")
        b.image = replace(b.image, coordinates={"nativeSpace": "screen", "toNative": (1, 0, 0, 1, 120, 0)})
        composite, _ = InterfaceImagePipeline(self.controller).run(self.app, [a, b])
        self.runtime.task_namespace["earlier"] = composite
        self.unconfirmed_a()
        await self.execute("print_image(history.png)")
        result = await self.execute("print_image(earlier.png)")
        with self.assertRaisesRegex(ComputerUseError, "no current image mapping"):
            await self.click(self.app)
        await self.click(window_scope(self.controller, self.app, ref(self.app, "b")), (140, 30))
        self.assertEqual(self.last_target(), b.target)
        image = next(block for block in result["content"] if block["type"] == "image")
        self.assertNotIn("Coordinate target=computer.app(", image["_meta"]["computer-use"]["caption"])

    async def historical_capture_is_displayed_without_new_input_authority(self, *, ended):
        await self.execute("old = observe(app, 'a')")
        state = self.app._instance
        self.assertIsNotNone(state.delivered_image)
        original, original_directory = dict(state.members["a"]), state.directory
        number, identity = ref(self.app, "a"), WindowIdentity.of(original)
        part = self.source_part("a", "historical", "red")
        part.source = SimpleNamespace(scope_confirmed=False, source_directory=original_directory)
        adopt(
            self.controller,
            self.app,
            directory(
                surface("b"),
                focus="b",
                partial=not ended,
                ended=(original,) if ended else (),
            ),
        )
        canvas, notes = InterfaceImagePipeline(self.controller).run(self.app, [part])
        self.assertIs(canvas.png, part.image.image)
        self.assertFalse(canvas.pieces[0].scope_confirmed)
        self.assertIsNone(canvas.for_window("a"))
        self.assertEqual(notes[-1].values[0].captures[0]["ref"], number)
        self.assertFalse(notes[-1].values[0].mapping_available)
        displayed = []
        register_image_delivery(canvas.png, lambda: displayed.append("pixels"))
        self.runtime.task_namespace["historical"] = canvas
        result = await self.execute("print_image(historical.png)")
        images = [block for block in result["content"] if block["type"] == "image"]
        self.assertEqual(len(images), 1)
        with Image.open(BytesIO(base64.b64decode(images[0]["data"]))) as shown, Image.open(BytesIO(part.image.image)) as raw:
            self.assertEqual(shown.crop((0, 0, *raw.size)).convert("RGBA").tobytes(), raw.convert("RGBA").tobytes())
        caption = images[0]["_meta"]["computer-use"]["caption"]
        self.assertIn(f"Window {number} image: historical capture (1–2 native ms)", caption)
        self.assertIn("current scope unconfirmed", caption)
        self.assertNotIn("Coordinate target=", caption)
        self.assertNotIn("superseded", caption)
        self.assertEqual(displayed, ["pixels"])
        self.assertIsNone(canvas.delivered)
        self.assertIsNone(state.delivered_image)
        self.assertNotIn(identity, state.window_images)
        self.assertNotIn(identity, state.sampled_window_images)
        self.assertNotIn("a", state.members)
        self.assertNotIn("a", state.windows.values())
        self.assertNotIn("historical", self.controller.port.capture_references)
        with self.assertRaisesRegex(ComputerUseError, "current scope is unconfirmed"):
            canvas.hit((20, 30))

    async def test_unconfirmed_capture_keeps_exact_historical_pixels_without_current_mapping(self):
        await self.historical_capture_is_displayed_without_new_input_authority(ended=False)

    async def test_authoritatively_ended_capture_keeps_exact_historical_pixels_without_current_mapping(self):
        await self.historical_capture_is_displayed_without_new_input_authority(ended=True)

    async def test_reused_native_slot_displays_both_lifetimes_without_rebinding_the_historical_region(self):
        original_directory = self.app._instance.directory
        old_number = ref(self.app, "a")
        historical = self.source_part("a", "historical", "red")
        historical.source = SimpleNamespace(scope_confirmed=False, source_directory=original_directory)
        adopt(self.controller, self.app, directory(surface("a", scope="replacement"), surface("b")))
        current_number = ref(self.app, "a")
        self.assertNotEqual(current_number, old_number)
        current = self.source_part("a", "current", "blue")
        gaps = []
        canvas, notes = InterfaceImagePipeline(self.controller).run(
            self.app,
            [historical, current],
            on_gap=gaps.append,
        )
        self.assertEqual(len(canvas.pieces), 2)
        self.assertEqual([piece.scope_confirmed for piece in canvas.pieces], [False, True])
        self.assertEqual([capture["ref"] for capture in notes[-1].values[0].captures], [old_number, current_number])
        with Image.open(BytesIO(canvas.png)) as pixels:
            self.assertEqual(pixels.getpixel((20, 30))[:3], (255, 0, 0))
            self.assertEqual(pixels.getpixel((136, 30))[:3], (0, 0, 255))
        self.assertEqual(len(gaps), 1)
        self.runtime.task_namespace["states"] = canvas
        result = await self.execute("print_image(states.png)")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn(
            f"Image point for window={current_number}: p = computer.app('editor').point((x, y), window={current_number})",
            text,
        )
        self.assertNotIn(f"Image point for window={old_number}:", text)
        image = next(block for block in result["content"] if block["type"] == "image")
        self.assertIn("arrangement is not a live window layout", image["_meta"]["computer-use"]["caption"])
        self.assertIn("separate", gaps[0].detail)
        await self.click(self.app, (136, 30))
        self.assertEqual(self.last_target(), current.image.target)
        with self.assertRaisesRegex(ComputerUseError, "current scope is unconfirmed"):
            await self.click(self.app, (20, 30))
        self.assertEqual(set(self.controller.port.capture_references), {"current"})

    async def test_budget_fallback_delivers_only_the_shown_window_mapping_and_coverage(self):
        clock = SimpleNamespace(now=0.0)
        budget = OperationBudget(1000, clock=lambda: clock.now)
        clock.now = 1.001
        with patch(
            "computer_use.interaction.read.acquisition.images.composite.pipeline.current_operation_budget",
            return_value=budget,
        ):
            result = await self.execute("limited = compose(app, ('a', 'b'))")
        self.assertEqual(sum(block["type"] == "image" for block in result["content"]), 1)
        state = self.runtime.task_namespace["limited"]
        data = observation_data(state)
        self.assertTrue(data["partial"])
        coverage = {record["window"]: record for record in data["window_coverage"]}
        self.assertEqual(coverage["a"]["captured"], ("image",))
        self.assertEqual(coverage["a"]["included"], ("image",))
        self.assertEqual(coverage["a"]["delivered"], ("image",))
        self.assertEqual(coverage["b"]["captured"], ("image",))
        self.assertEqual(coverage["b"]["included"], ())
        self.assertEqual(coverage["b"]["delivered"], ())
        self.assertEqual(coverage["b"]["missing"], ("image",))
        self.assertEqual(len(self.composition_gaps), 1)
        canvas = self.app._instance.delivered_image
        self.assertIs(canvas.png, self.captures[0].png)
        self.assertEqual([piece.window for piece in canvas.pieces], ["a"])
        self.assertNotIn(WindowIdentity.of(self.app._instance.members["b"]), self.app._instance.window_images)
        await self.click(self.window)
        self.assertEqual(self.last_target(), canvas.pieces[0].image.target)
        self.assertEqual(self.write.arun.call_args.args[0].intent.parameters, {"x": 20.0, "y": 30.0})
        b = window_scope(self.controller, self.app, ref(self.app, "b"))
        with self.assertRaisesRegex(ComputerUseError, "no current image mapping"):
            await self.click(b)

    async def test_fallback_raw_pixels_replace_composite_coordinates_only_after_delivery(self):
        await self.execute("original = compose(app, ('a', 'b'))")
        original = self.app._instance.delivered_image
        old_target = original.pieces[1].image.target
        clock = SimpleNamespace(now=0.0)
        budget = OperationBudget(1000, clock=lambda: clock.now)
        clock.now = 1.001
        with patch(
            "computer_use.interaction.read.acquisition.images.composite.pipeline.current_operation_budget",
            return_value=budget,
        ):
            await self.execute("limited = compose(app, ('b', 'a'))\nclick(app, (140, 30))")
        self.assertEqual(self.last_target(), old_target)
        self.assertEqual(original.pieces[1].box, (120, 0, 100, 80))
        current = self.app._instance.delivered_image
        self.assertEqual(current.pieces[0].window, "b")
        self.assertEqual(current.pieces[0].box, (0, 0, 100, 80))
        self.assertIsNot(current.png, original.png)
        b = window_scope(self.controller, self.app, ref(self.app, "b"))
        await self.click(b, (20, 30))
        self.assertEqual(self.last_target(), current.pieces[0].image.target)
        self.assertNotEqual(self.last_target(), old_target)
        with self.assertRaisesRegex(ComputerUseError, "ruler margin"):
            await self.click(b, (140, 30))

    async def test_delivery_required_host_acknowledges_the_public_window_png(self):
        set_observation_handler(None)
        callbacks = []
        with patch("computer_use.session.operations._guard", None):
            first = self.observe(self.window, "a")
            public = first.screenshot
            self.assertEqual(capture_metadata(public), capture_metadata(first.source_screenshot))
            self.assertEqual(capture_metadata(public)["id"], "capture-0")
            register_image_delivery(first.source_screenshot, lambda: callbacks.append("source"))
            register_image_delivery(public, lambda: callbacks.append("presentation"))
            images_state.image_delivered(memoryview(public).tobytes())
            with self.assertRaises(ComputerUseError):
                await asyncio.to_thread(self.app.point, (99, 79), window=ref(self.app, "a"))
            self.assertEqual(callbacks, [])
            images_state.image_delivered(public)
            point = await asyncio.to_thread(self.app.point, (99, 79), window=ref(self.app, "a"))
            self.assertEqual(point._binding.capture, "capture-0")
            self.assertEqual(point._image.delivered_coordinates.content_size, (100, 80))
            with self.assertRaisesRegex(ComputerUseError, "ruler margin"):
                await asyncio.to_thread(self.app.point, (100, 79), window=ref(self.app, "a"))
            second = self.observe(self.window, "a")
            self.assertEqual(public, second.screenshot)
            images_state.image_delivered(bytes(second.screenshot))
            images_state.image_delivered(public)
            self.assertCountEqual(callbacks, ("source", "presentation"))
            await self.click(self.window, (99, 79))
            self.assertEqual(self.last_target().capture, "capture-1")
            third = self.observe(self.window, "a")
            third.screenshot[-1] ^= 1
            images_state.image_delivered(third.screenshot)
            await self.click(self.window, (99, 79))
            self.assertEqual(self.last_target().capture, "capture-1")

    async def test_delivering_native_pixels_does_not_acknowledge_an_unseen_public_frame(self):
        set_observation_handler(None)
        state = self.observe(self.window, "a")
        callbacks = []
        register_image_delivery(state.screenshot, lambda: callbacks.append("frame"))
        register_image_delivery(state.source_screenshot, lambda: callbacks.append("native"))
        images_state.image_delivered(state.source_screenshot)
        self.assertEqual(callbacks, ["native"])
        images_state.image_delivered(state.screenshot)
        self.assertEqual(callbacks, ["native", "frame"])

    async def test_direct_sdk_return_commits_png_without_mcp_authorization(self):
        set_observation_handler(None)
        images_state._delivery_required = False
        try:
            state = self.observe(self.alias, "b")
            image = self.alias._image
            self.assertIs(state.source_screenshot, image.png)
            with Image.open(BytesIO(state.screenshot)) as shown, Image.open(BytesIO(image.png)) as raw:
                self.assertEqual(shown.size, (raw.width + 64, raw.height + 38))
                self.assertEqual(shown.crop((0, 0, *raw.size)).tobytes(), raw.convert("RGBA").tobytes())
                # This branch exercises the standalone SDK while the fixture also owns an idle MCP host.
                with patch("computer_use.session.operations._guard", None):
                    preview = await asyncio.to_thread(lambda: self.app.point((99, 79)).preview())
                with Image.open(BytesIO(preview)) as detail:
                    self.assertEqual(detail.getpixel((110 * 3, 25 + (84 - 22) * 3)), shown.getpixel((110, 84))[:3])
            with patch("computer_use.session.operations._guard", None), self.assertRaises(ComputerUseError):
                await asyncio.to_thread(self.app.point, (101, 10))
            self.assertIs(self.app._instance.delivered_image, image)
            await self.click(self.app)
            self.assertEqual(self.last_target(), image.pieces[0].image.target)
        finally:
            set_observation_handler(self.runtime.observation)
            images_state._delivery_required = True
