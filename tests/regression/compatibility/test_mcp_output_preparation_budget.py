"""A presentation deadline preserves completed effects and exact image authority."""

import base64
import unittest
from io import BytesIO
from unittest.mock import patch

import pytest
from computer_use.client.host import (
    set_action_handler,
    set_diagnostic_handler,
    set_execution_guard,
    set_observation_handler,
    set_preview_handler,
    set_text_page_handler,
)
from computer_use.client.images import register_image
from computer_use.json import dumps, utf8
from computer_use.protocol.captures import decode_capture
from computer_use.protocol.png import PNG
from computer_use.session import images
from computer_use.session.events import observation_completed, register_observation_delivery
from computer_use.session.observation import lazy_observation
from computer_use.session.operations import current_operation_budget, operation_budget
from computer_use_mcp.image_delivery import prepare_image
from computer_use_mcp.output import OutputBuffer
from computer_use_mcp.runtime import Runtime
from PIL import Image

from regression.compatibility.test_mcp_default_diff_delivery import fixture


def uncompressed_image(color, size=1024):
    buffer = BytesIO()
    Image.new("RGB", (size, size), color).save(buffer, "PNG", compress_level=0)
    return PNG(buffer.getvalue())


def test_image_admission_does_not_reserialize_the_base64_body():
    payload = base64.b64encode(bytes(range(256)) * 128).decode("ascii")
    block = {"type": "image", "mimeType": "image/png", "data": payload, "_meta": {"caption": "标题"}}
    expected = len(utf8(dumps(block)))
    with patch("computer_use_mcp.output.dumps", wraps=dumps) as encode:
        assert OutputBuffer.encoded_size(block) == expected
        assert all(payload not in str(call.args) for call in encode.call_args_list)
    for value in ('quote"', "back\\slash", "control\u0000", "new\nline", "😄"):
        unusual = {**block, "data": value}
        assert OutputBuffer.encoded_size(unusual) == len(utf8(dumps(unusual)))


@pytest.mark.usefixtures("native_read")
class OutputPreparationBudgetTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.addCleanup(setattr, images, "_delivery_required", images.image_delivery_required())
        self.events, self.tree_acks, self.image_acks = [], [], []
        self.runtime = Runtime(self.events.append, computer_factory=object)
        observe, _ = fixture()
        self.captured = observe("Initial", publish=False)
        self.document = self.captured["document"]
        buffer = BytesIO()
        Image.new("RGB", (20, 20), "white").save(buffer, "PNG")
        self.png = PNG(buffer.getvalue())
        register_image(self.png, {"kind": "desktop", "delivered": lambda *_: self.image_acks.append(self.png)})
        self.state = lazy_observation(self.document, self.png)
        register_observation_delivery(self.state, lambda: self.tree_acks.append(self.state))
        self.captured["state"] = self.state
        self.budget = None

        def capture(expired=False, timeout_ms=1000, elapsed=0):
            with operation_budget(timeout_ms) as budget:
                self.budget = budget
                if elapsed:
                    budget._clock = lambda: budget.started + elapsed
                if expired:
                    budget._clock = lambda: budget.deadline + 1
                observation_completed(self.captured)
            return self.state

        self.runtime.task_namespace.update(
            capture=lambda expired=False, timeout_ms=1000, elapsed=0: self.runtime.executor.call(
                capture, expired, timeout_ms, elapsed
            ),
            expire=lambda: setattr(self.budget, "_clock", lambda: self.budget.deadline + 1),
            action=lambda: self.runtime.executor.call(
                self.runtime.action, {"target": "button", "status": "dispatched", "detail": "Sent once."}
            ),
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

    async def execute(self, code, execution_id=1, *, final_byte_limit=None):
        message = {"executionId": execution_id, "code": code}
        if final_byte_limit is None:
            return await self.runtime.execute(message)
        finish = self.runtime.finish

        async def finish_with_limit(error):
            # Exercise the final response independently of image fitting during script execution.
            with patch.object(OutputBuffer, "BYTE_LIMIT", final_byte_limit):
                return await finish(error)

        with patch.object(self.runtime, "finish", side_effect=finish_with_limit):
            return await self.runtime.execute(message)

    async def test_terminal_error_keeps_admitted_images_within_the_byte_budget(self):
        self.runtime.task_namespace["frame"] = self.png
        content = (await self.execute("print_image(frame)"))["content"]
        byte_limit = sum(map(OutputBuffer.encoded_size, content))

        result = await self.execute(
            "print_image(frame)\nraise ValueError('failure')", execution_id=2, final_byte_limit=byte_limit,
        )

        self.assertTrue(result["isError"])
        self.assertLessEqual(sum(map(OutputBuffer.encoded_size, result["content"])), byte_limit)
        (frame,) = [block for block in result["content"] if block["type"] == "image"]
        self.assertEqual(frame["data"], next(block["data"] for block in content if block["type"] == "image"))
        self.assertEqual(result["_meta"]["computer-use"]["terminalDiagnostic"], "ValueError: failure")

    async def test_terminal_error_keeps_admitted_blocks_within_the_block_budget(self):
        self.runtime.task_namespace["block"] = lambda: self.runtime.emit({"type": "text", "text": "prior content"})
        result = await self.execute(f"for _ in range({OutputBuffer.BLOCK_LIMIT}): block()\nraise ValueError('failure')")

        self.assertTrue(result["isError"])
        self.assertEqual(len(result["content"]), OutputBuffer.BLOCK_LIMIT)
        self.assertEqual(
            result["content"][:-1], [{"type": "text", "text": "prior content"}] * (OutputBuffer.BLOCK_LIMIT - 1)
        )
        self.assertEqual(result["content"][-1]["text"], "prior content\n\nValueError: failure")
        self.assertNotIn("terminalDiagnostic", result["_meta"]["computer-use"])
        chars = result["_meta"]["computer-use"]["terminalSuffixChars"]
        self.assertEqual(result["content"][-1]["text"][-chars:], "ValueError: failure")



    async def test_read_between_receipt_and_failure_keeps_the_diagnostic_in_the_last_block(self):
        self.runtime.task_namespace["state"] = self.state
        with patch.object(OutputBuffer, "BLOCK_LIMIT", 1):
            result = await self.execute("action()\nstate.read_details()\nraise ValueError('failure')")

        self.assertTrue(result["isError"])
        (block,) = result["content"]
        self.assertIn("Action [dispatched]: #1 button. Sent once.", block["text"])
        self.assertIn("Initial", block["text"])
        self.assertTrue(block["text"].endswith("ValueError: failure"), block["text"])

    async def test_terminal_diagnostic_reclaims_only_stdout_when_receipts_share_the_block(self):
        receipt = "Action [dispatched]: #1 button. Sent once."
        space = 256 * 1024 - len(receipt) - 1
        bulk = f"print('é' * {space // 2} + 'x' * {space % 2})"
        for execution_id, code in enumerate(("action()\n" + bulk, bulk + "\naction()"), start=1):
            result = await self.execute(code + "\nraise ValueError('failure')", execution_id=execution_id)
            self.assertTrue(result["isError"])
            self.assertEqual(result["_meta"]["computer-use"]["terminalDiagnostic"], "ValueError: failure")
            (block,) = result["content"]
            self.assertLessEqual(len(block["text"].encode()), 256 * 1024)
            self.assertIn(receipt, block["text"])
            self.assertIn("ValueError: failure", block["text"])

    async def test_default_operation_publishes_tree_and_image_after_two_seconds(self):
        result = await self.execute("state = capture(timeout_ms=None, elapsed=3.1)")
        self.assertFalse(result.get("isError"), result)
        self.assertIsNone(self.budget.timeout_ms)
        self.assertFalse(self.budget.expired)
        self.assertTrue(self.budget.target_exceeded)
        self.assertEqual(self.tree_acks, [self.state])
        self.assertEqual(self.image_acks, [self.png])
        self.assertEqual(sum(block["type"] == "image" for block in result["content"]), 1)
        self.assertIn("Form", "\n".join(block["text"] for block in result["content"] if block["type"] == "text"))

    async def test_image_encoding_happens_in_original_budget_and_completed_draft_survives_later_expiry(self):
        budgets = []

        def encode(png):
            budgets.append(current_operation_budget())
            return prepare_image(png)

        with patch("computer_use_mcp.runtime.prepare_image", side_effect=encode):
            result = await self.execute("state = capture()\nexpire()")
        self.assertFalse(result.get("isError"), result)
        self.assertEqual(budgets, [self.budget])
        self.assertTrue(self.budget.expired)
        self.assertEqual(self.tree_acks, [self.state])
        self.assertEqual(self.image_acks, [self.png])
        self.assertEqual(sum(block["type"] == "image" for block in result["content"]), 1)

    async def test_expired_text_preparation_keeps_receipt_and_ready_image_without_acknowledging_tree(self):
        original = self.runtime.presenter.prepare

        def expire_after_image(observation, budget):
            self.assertIs(budget, self.budget)
            budget._clock = lambda: budget.deadline + 1
            return original(observation, budget)

        with patch.object(self.runtime.presenter, "prepare", side_effect=expire_after_image):
            result = await self.execute("action()\ncapture()")
        self.assertTrue(result.get("isError"), result)
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertEqual(text.count("Action [dispatched]"), 1)
        self.assertIn("Observation presentation: partial [original operation deadline]", text)
        self.assertIn("Tree delivery: not acknowledged", text)
        self.assertEqual(self.tree_acks, [])
        self.assertEqual(self.image_acks, [self.png])
        self.assertFalse(self.runtime.presenter._baselines.memory)

    async def test_expiry_before_image_preparation_does_not_start_encoding_during_finish(self):
        with patch("computer_use_mcp.runtime.prepare_image", side_effect=AssertionError("late image encoding")):
            result = await self.execute("capture(True)")
        self.assertTrue(result.get("isError"), result)
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn("Prepared image: unavailable", text)
        self.assertEqual(self.tree_acks, [])
        self.assertEqual(self.image_acks, [])
        self.assertFalse(any(block["type"] == "image" for block in result["content"]))

    async def test_oversized_observation_retains_detail_pages_receipt_and_image(self):
        with patch.object(self.runtime.presenter, "text", return_value="表" * 100_000):
            result = await self.execute("capture()\naction()")
        self.assertFalse(result.get("isError"), result)
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn("Tree: deferred (MCP text budget)", text)
        self.assertIn("captured_observation_1.read_details()", text)
        self.assertIn("Action [dispatched]", text)
        self.assertLessEqual(len(text.encode()), 256 * 1024)
        self.assertEqual(sum(block["type"] == "image" for block in result["content"]), 1)
        self.assertEqual(self.image_acks, [self.png])
        self.assertEqual(self.tree_acks, [])
        self.assertFalse(self.runtime.presenter._baselines.memory)
        self.assertIs(self.runtime.task_namespace["captured_observation_1"], self.state)

        details = await self.execute("print(captured_observation_1.read_details().text)")
        self.assertFalse(details.get("isError"), details)
        self.assertIn("Form", details["content"][0]["text"])
        self.assertEqual(self.tree_acks, [])

    def register_long_window_caption(self):
        register_image(self.png, {
            "kind": "window", "selector": "editor", "context": "Window title: " + "表" * 140,
            "delivered": lambda *_: self.image_acks.append(self.png),
        })

    async def test_paired_caption_uses_the_window_context_already_in_the_observation(self):
        self.register_long_window_caption()
        with patch.object(self.runtime.presenter, "text", return_value="Form\nWindow title: " + "表" * 140):
            result = await self.execute(f"print('x' * {OutputBuffer.TEXT_LIMIT - 806})\ncapture()")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertFalse(result.get("isError"), text[-400:])
        self.assertEqual(text.count("Window title: " + "表" * 140), 1)
        self.assertNotIn("deferred", text)
        self.assertEqual(self.tree_acks, [self.state])
        self.assertEqual(self.image_acks, [self.png])

    async def test_large_standalone_caption_does_not_hide_both_continuations(self):
        # The tree alone fits, but the standalone caption is too long.
        # Both exact continuations still fit beside the dispatched receipt.
        self.register_long_window_caption()
        result = await self.execute(f"print('x' * {OutputBuffer.TEXT_LIMIT - 262})\ncapture()\naction()")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertFalse(result.get("isError"), text[-400:])
        self.assertEqual(text.count("Action [dispatched]"), 1)
        self.assertIn("captured_observation_1.read_details()", text)
        self.assertIn("print_image(captured_image_1)", text)
        self.assertEqual(self.tree_acks, [])
        self.assertEqual(self.image_acks, [])
        self.assertFalse(self.runtime.presenter._baselines.memory)

        details = await self.execute("print(captured_observation_1.read_details().text)", execution_id=2)
        self.assertIn("Form", details["content"][0]["text"])
        self.assertEqual(self.image_acks, [])
        continuation = await self.execute("print_image(captured_image_1)", execution_id=3)
        (frame,) = [block for block in continuation["content"] if block["type"] == "image"]
        self.assertEqual(base64.b64decode(frame["data"]), prepare_image(self.png).png)
        self.assertEqual(self.image_acks, [self.png])
        self.assertEqual(self.tree_acks, [])

    async def test_standalone_caption_only_fits_if_it_displaces_the_tree_continuation(self):
        self.register_long_window_caption()
        with patch.object(self.runtime.presenter, "text", return_value="表" * 300):
            result = await self.execute(f"print('x' * {OutputBuffer.TEXT_LIMIT - 760})\ncapture()")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertFalse(result.get("isError"), text[-400:])
        self.assertIn("captured_observation_1.read_details()", text)
        self.assertIn("print_image(captured_image_1)", text)
        self.assertEqual(self.tree_acks, [])
        self.assertEqual(self.image_acks, [])

    async def test_short_image_notice_leaves_the_complete_tree_next_to_the_receipt(self):
        self.register_long_window_caption()
        result = await self.execute(f"print('x' * {OutputBuffer.TEXT_LIMIT - 298})\ncapture()\naction()")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertFalse(result.get("isError"), text[-400:])
        self.assertEqual(text.count("Action [dispatched]"), 1)
        self.assertIn("Unchanged unrelated control", text)
        self.assertIn("print_image(captured_image_1)", text)
        self.assertEqual(self.tree_acks, [self.state])
        self.assertEqual(self.image_acks, [])

    async def test_short_tree_notice_leaves_the_original_standalone_image_and_caption(self):
        self.register_long_window_caption()
        with patch.object(self.runtime.presenter, "text", return_value="表" * 300):
            result = await self.execute(f"print('x' * {OutputBuffer.TEXT_LIMIT - 806})\ncapture()")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertFalse(result.get("isError"), text[-400:])
        self.assertIn("captured_observation_1.read_details()", text)
        self.assertIn("Window title: " + "表" * 140, text)
        (frame,) = [block for block in result["content"] if block["type"] == "image"]
        self.assertIn("computer.app('editor').point((x, y))", text)
        self.assertIn("Never pass window pixels to computer.point.", frame["_meta"]["computer-use"]["caption"])
        self.assertEqual(base64.b64decode(frame["data"]), prepare_image(self.png).png)
        self.assertEqual(self.tree_acks, [])
        self.assertEqual(self.image_acks, [self.png])

    async def test_small_remaining_budget_can_still_name_both_original_sources(self):
        self.register_long_window_caption()
        with patch.object(self.runtime.presenter, "text", return_value="表" * 300):
            result = await self.execute(f"print('x' * {OutputBuffer.TEXT_LIMIT - 172})\ncapture()\naction()")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertFalse(result.get("isError"), text[-400:])
        self.assertEqual(text.count("Action [dispatched]"), 1)
        self.assertIn("captured_observation_1.read_details()", text)
        self.assertIn("print_image(captured_image_1)", text)
        self.assertFalse(self.tree_acks or self.image_acks)
        details = await self.execute("print(captured_observation_1.read_details())", execution_id=2)
        self.assertIn("Form", details["content"][0]["text"])
        continuation = await self.execute("print_image(captured_image_1)", execution_id=3)
        (frame,) = [block for block in continuation["content"] if block["type"] == "image"]
        self.assertEqual(base64.b64decode(frame["data"]), prepare_image(self.png).png)
        self.assertEqual(self.image_acks, [self.png])
        self.assertEqual(self.tree_acks, [])

    async def test_full_stdout_and_script_failure_keep_the_deferred_capture_address(self):
        self.captured["state"] = lazy_observation(self.document)
        self.captured["explicitRead"] = True
        with patch.object(OutputBuffer, "TEXT_LIMIT", 768):
            result = await self.execute("action()\nprint('x' * 700)\ncapture()\nraise ValueError('late error')")
        self.assertTrue(result["isError"])
        text = "\n".join(block["text"] for block in result["content"])
        self.assertIn("Action [dispatched]", text)
        self.assertIn("ValueError: late error", text)
        self.assertIn("captured_observation_1.read_details()", text)
        self.assertEqual(result["_meta"]["computer-use"]["observationBlocks"], [])
        self.assertFalse(self.runtime.presenter._baselines.memory)
        self.assertLessEqual(sum(len(block["text"].encode()) for block in result["content"]), 768)

    async def test_receipt_filling_last_slot_still_reports_why_the_live_tree_is_missing(self):
        self.captured["state"] = lazy_observation(self.document)
        self.captured["explicitRead"] = True
        with patch.object(OutputBuffer, "BLOCK_LIMIT", 1):
            result = await self.execute("action()\ncapture()")
        self.assertTrue(result["isError"])
        (block,) = result["content"]
        receipt, diagnostic = block["text"].rsplit("\n\n", 1)
        self.assertIn("Action [dispatched]", receipt)
        self.assertIn("Output limit reached", diagnostic)
        self.assertIn("captured_observation_1.read_details()", diagnostic)
        self.assertNotIn("image continuation", diagnostic)
        meta = result["_meta"]["computer-use"]
        self.assertEqual(meta["observationBlocks"], [])
        self.assertEqual(meta["terminalSuffixChars"], len(diagnostic))
        self.assertEqual(len(meta["receipts"]), 1)
        details = await self.execute("print(captured_observation_1.read_details())", execution_id=2)
        self.assertIn("Form", details["content"][0]["text"])

    async def test_observation_does_not_consume_space_for_later_receipt(self):
        # The rendered text by itself fits, but not beside its image and a
        # receipt already accepted while the script ran.
        with patch.object(self.runtime.presenter, "text", return_value="o" * (256 * 1024 - 128)):
            result = await self.execute("capture()\nprint('x' * 128)\naction()")
        self.assertFalse(result.get("isError"), result)
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn("Tree: deferred (MCP text budget)", text)
        self.assertIn("Action [dispatched]", text)
        self.assertEqual(self.image_acks, [self.png])
        self.assertEqual(self.tree_acks, [])

    async def test_image_over_output_budget_can_be_delivered_in_the_next_call(self):
        snapshots = [uncompressed_image(color, 512) for color in ("white", "black")]
        register_image(snapshots[1], {"kind": "desktop", "delivered": lambda *_: self.image_acks.append(snapshots[1])})
        self.state = lazy_observation(self.document, snapshots[1])
        self.captured["state"] = self.state
        self.runtime.task_namespace["first"] = snapshots[0]

        with patch.object(OutputBuffer, "BLOCK_LIMIT", 5):
            result = await self.execute("print_image(first)\ncapture()\naction()")
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertFalse(result.get("isError"), text[-600:])
        self.assertEqual(text.count("Action [dispatched]"), 1)
        self.assertIn("print_image(captured_image_1)", text)
        self.assertNotIn("Image 1.2\n", text)
        (first,) = [block for block in result["content"] if block["type"] == "image"]
        self.assertEqual(base64.b64decode(first["data"]), snapshots[0])
        self.assertEqual(self.image_acks, [])

        with patch("computer_use_mcp.runtime.prepare_image", side_effect=AssertionError("deferred image re-encoding")):
            continuation = await self.execute("print_image(captured_image_1)", execution_id=2)
        self.assertFalse(continuation.get("isError"))
        (second,) = [block for block in continuation["content"] if block["type"] == "image"]
        self.assertEqual(base64.b64decode(second["data"]), prepare_image(snapshots[1]).png)
        self.assertEqual(self.image_acks, [snapshots[1]])

    async def test_reprinting_the_same_prepared_frame_reuses_its_deferred_delivery(self):
        first, observed = uncompressed_image("white", 512), uncompressed_image("black", 512)
        register_image(observed, {"kind": "desktop", "delivered": lambda *_: self.image_acks.append(observed)})
        self.state = lazy_observation(self.document, observed)
        self.captured["state"] = self.state
        self.runtime.task_namespace["first"] = first

        with patch.object(OutputBuffer, "BLOCK_LIMIT", 5):
            code = "print_image(first)\nstate = capture()\nprint_image(state.screenshot)\naction()"
            result = await self.execute(code)
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertFalse(result.get("isError"), text[-600:])
        self.assertEqual(text.count("Image: deferred"), 1)
        self.assertEqual(text.count("Action [dispatched]"), 1)
        self.assertEqual(self.image_acks, [])

        continuation = await self.execute("print_image(captured_image_1)", execution_id=2)
        (frame,) = [block for block in continuation["content"] if block["type"] == "image"]
        self.assertEqual(base64.b64decode(frame["data"]), prepare_image(observed).png)
        self.assertEqual(self.image_acks, [observed])

    async def test_split_print_reserves_one_merged_block_for_the_same_text(self):
        picture = uncompressed_image("black", 512)
        self.runtime.task_namespace["picture"] = picture
        prefix = "print('prefix')\nprint_image(picture)\nlines = [f'row {i:04}' for i in range(4000)]\n"
        combined = await self.execute(prefix + "print('\\n'.join(lines))")
        byte_limit = sum(map(OutputBuffer.encoded_size, combined["content"]))
        split = await self.execute(
            prefix + "for line in lines:\n    print(line)", execution_id=2, final_byte_limit=byte_limit,
        )

        for result in (combined, split):
            self.assertFalse(result.get("isError"))
            self.assertEqual(sum(map(OutputBuffer.encoded_size, result["content"])), byte_limit)
            (frame,) = [block for block in result["content"] if block["type"] == "image"]
            self.assertEqual(base64.b64decode(frame["data"]), picture)
        combined_text = [block["text"] for block in combined["content"] if block["type"] == "text"]
        split_text = [block["text"] for block in split["content"] if block["type"] == "text"]
        self.assertEqual(split_text[-1], combined_text[-1])

    async def test_single_oversized_image_is_fitted_before_delivery_with_the_receipt(self):
        self.runtime.task_namespace["too_large"] = uncompressed_image("black", 1536)
        with patch.object(self.runtime, "record_image", wraps=self.runtime.record_image) as sent:
            result = await self.execute("print_image(too_large)\naction()")

        self.assertFalse(result.get("isError"))
        self.assertLessEqual(sum(map(OutputBuffer.encoded_size, result["content"])), OutputBuffer.BYTE_LIMIT)
        (frame,) = [block for block in result["content"] if block["type"] == "image"]
        with Image.open(BytesIO(base64.b64decode(frame["data"]))) as fitted:
            delivery = sent.call_args.args[1]
            self.assertEqual(delivery.coordinates.source_size, (1536, 1536))
            self.assertEqual(delivery.coordinates.delivered_size, fitted.size)
            self.assertLessEqual(max(fitted.size), 1536)
            self.assertEqual(fitted.convert("RGB").getpixel((0, 0)), (0, 0, 0))
        self.assertIn("Action [dispatched]", result["content"][-1]["text"])
        self.assertNotIn("captured_image_1", self.runtime.task_namespace)

    async def test_image_eviction_does_not_replace_the_new_continuation_name(self):
        namespace = self.runtime.task_namespace
        namespace.update(
            first=uncompressed_image("white", 512),
            second=uncompressed_image("black", 512),
            third=uncompressed_image("red", 512),
        )
        with (
            patch.object(OutputBuffer, "BLOCK_LIMIT", 3),
            patch("computer_use_mcp.runtime._CAPTURED_IMAGE_BYTES", 5 * 1024 * 1024),
        ):
            await self.execute("print_image(first)\nprint_image(second)")
            self.assertIn("captured_image_1", namespace)
            result = await self.execute("print_image(first)\nprint_image(third)", execution_id=2)
            self.assertNotIn("captured_image_1", namespace)
            text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
            self.assertIn("print_image(captured_image_2)", text)
            self.assertEqual(namespace["captured_image_2"], namespace["third"])
            retrieved = await self.execute("print_image(captured_image_2)", execution_id=3)
        (third,) = [block for block in retrieved["content"] if block["type"] == "image"]
        self.assertEqual(base64.b64decode(third["data"]), namespace["third"])

    async def test_image_leaves_a_block_for_the_last_receipt(self):
        def emit_line(number):
            self.runtime.executor.call(self.runtime.emit, {"type": "text", "text": f"line {number}"})

        self.runtime.task_namespace.update(picture=self.png, emit_line=emit_line)
        outcome = await self.execute("print_image(picture)\nfor n in range(126):\n    emit_line(n)\naction()")
        self.assertFalse(outcome.get("isError"))
        text = "\n".join(block["text"] for block in outcome["content"] if block["type"] == "text")
        self.assertIn("Action [dispatched]: #1 button. Sent once.", text)
        self.assertIn("print_image(captured_image_1)", text)
        self.assertEqual(len(outcome["content"]), 128)

    async def test_richer_caption_is_only_substituted_when_it_fits(self):
        first = uncompressed_image("white", 512)
        encoded = base64.b64encode(first).decode("ascii")
        enriched = decode_capture({
            "id": "enriched", "kind": "window", "scope": "fixture-window",
            "startedAt": 1, "completedAt": 2, "width": 512, "height": 512, "png": encoded,
            "visualText": {
                "source": "macOSVision", "status": "complete", "language": "en", "truncated": False,
                "lines": [
                    {"text": "Recognized fixture text " * 6, "rect": {"x": 2, "y": 3, "width": 9, "height": 12}}
                    for _ in range(50)
                ],
            },
        }, "window")
        source = {"kind": "window", "selector": "fixture", "coordinateScope": ("window", "session", ("window",))}
        for frame in (first, enriched):
            register_image(frame, {**source, "delivered": lambda *_, image=frame: self.image_acks.append(image)})
        namespace = self.runtime.task_namespace
        namespace.update(first=first, enriched=enriched)
        before = await self.execute("print_image(first)\naction()")
        byte_limit = sum(map(OutputBuffer.encoded_size, before["content"]))
        code = "print_image(first)\nprint_image(enriched)\naction()"
        for execution_id, limit in enumerate((byte_limit, OutputBuffer.BYTE_LIMIT), 2):
            result = await self.execute(code, execution_id=execution_id, final_byte_limit=limit)
            self.assertFalse(result.get("isError"))
            self.assertLessEqual(sum(map(OutputBuffer.encoded_size, result["content"])), limit)
            (image,) = [block for block in result["content"] if block["type"] == "image"]
            self.assertEqual(
                "Recognized fixture text" in image["_meta"]["computer-use"]["caption"], limit > byte_limit,
            )
            self.assertTrue(result["content"][-1]["text"].startswith("Action [dispatched]"))
            self.assertEqual(any(ack is enriched for ack in self.image_acks), limit > byte_limit)
            self.assertFalse(self.runtime._captured_images)

    async def test_terminal_message_in_tree_block_never_becomes_trimmable_history(self):
        with patch.object(OutputBuffer, "BLOCK_LIMIT", 1):
            result = await self.execute("state = capture()\nraise RuntimeError('Do not replay.')")
        block, = result["content"]
        self.assertIn("Form", block["text"])
        self.assertIn("Do not replay.", block["text"])
        self.assertFalse(result["_meta"]["computer-use"]["observationBlocks"])


class PurePresentationCheckpointTests(unittest.TestCase):
    def deadline_after_two_batches(self):
        from computer_use.session.operations import OperationDeadlineExceeded

        visits = []

        def checkpoint():
            visits.append(True)
            if len(visits) == 2:
                raise OperationDeadlineExceeded("injected original deadline")
            return 1

        return visits, checkpoint

    def test_size_loop_yields_inside_large_collections(self):
        from computer_use.interaction.read.presentation.sizing import DocumentSize
        from computer_use.session.operations import OperationDeadlineExceeded

        visits, checkpoint = self.deadline_after_two_batches()
        source = {"large": tuple(range(100_000))}
        with self.assertRaises(OperationDeadlineExceeded):
            DocumentSize(checkpoint=checkpoint).data(source)
        self.assertEqual(len(visits), 2)
        self.assertEqual(source["large"][-1], 99_999)


class PresentationBudgetBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_cpu_stage_uses_sdk_clock_and_keeps_original_control_metadata(self):
        from computer_use.interaction.read.acquisition.model import AcquiredObservation, Components
        from computer_use.interaction.read.pipeline import _PrepareCapturedObservation
        from computer_use.pipeline.core import Control

        flow = _PrepareCapturedObservation(object())

        def cancelled():
            return False

        original = Control(
            remaining=lambda: (_ for _ in ()).throw(AssertionError("native component clock reused")),
            cancelled=cancelled,
            call_id="original-call",
            path=("parent",),
        )
        marker = AcquiredObservation(None, None, None, Components(None), (), False)

        def inspect(value, control):
            self.assertIs(value, marker)
            self.assertIs(control.cancelled, cancelled)
            self.assertEqual(control.call_id, "original-call")
            self.assertTrue(control.path[:1] == ("parent",))
            control.remaining()
            return value

        with patch.object(flow.presentation, "run", side_effect=inspect), operation_budget(1000) as budget:
            self.assertIs(flow.run(marker, original), marker)
            budget._clock = lambda: budget.deadline + 1
            retained = flow.run(marker, original)
            self.assertFalse(retained.snapshots_numbered)
            self.assertIs(retained.acquired.components, marker.components)
            self.assertEqual(retained.acquired.gaps[-1].component, "presentation")

    async def test_private_reader_component_expiry_does_not_invent_a_cpu_deadline(self):
        from computer_use.interaction.read.pipeline import _PrepareCapturedObservation
        from computer_use.pipeline.core import Control

        flow = _PrepareCapturedObservation(object())
        original = Control(remaining=lambda: (_ for _ in ()).throw(TimeoutError("native component exhausted")))
        seen = []
        with patch.object(flow.presentation, "run", side_effect=lambda value, control: seen.append(control)):
            flow.run(object(), original)
        self.assertEqual(len(seen), 1)
        self.assertIsNone(seen[0].remaining)
