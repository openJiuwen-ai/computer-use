"""Offline model output, decision-frame binding and screenshot-only waits."""

import asyncio
import json
import threading
import time
import unittest
from itertools import count
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fixtures_async import Screen
from PIL import Image

from computer_use_agent.async_agent.commands import read_action
from computer_use_agent.async_agent.common import PROVIDERS
from computer_use_agent.async_agent.device import Device, has_menu
from computer_use_agent.async_agent.journal import Journal
from computer_use_agent.async_agent.replies import AnswerPreview, history_content, output_lines
from computer_use_agent.async_agent.stability import HISTORY, LIMIT, QUIET, SIZE, TRANSITION, UNCHANGED, Stability
from computer_use_agent.async_agent.targets import bounds, scroll_step
from computer_use_agent.async_agent.windows import UnknownWindow, Windows
from computer_use_agent.async_agent.wire import Trace

CFG = SimpleNamespace(scope="desktop")

CALL = "<tool_call>\n<function=click_xy 40 10>\n</function>\n</tool_call>"
TAIL = '\n\n观察结果。<tool_call>oi=200>\n<sh>\n{"观察":"完成"}\n</sh>\n</tool_call>'


def dsml(op, arg, value):
    return (
        f'<｜｜DSML｜｜ calls>\n<｜｜DSML｜｜ invoke name="{op}">\n'
        f'<｜｜DSML｜｜ parameter name="{arg}" string="true">{value}</｜｜DSML｜｜ parameter>\n'
        "</｜｜DSML｜｜ invoke>\n</｜｜DSML｜｜ calls>"
    )


class TestReplies(unittest.TestCase):
    def test_repeated_direction_keys_have_one_receipt_per_stroke(self):
        raw = "fact move\nkey down+down\nkey Shift+Right+Right+Right\nkey tab\nEND"
        expanded = ["fact move", "key down", "key down", *(["key Shift+Right"] * 3), "key tab"]
        self.assertEqual(output_lines(raw), expanded)
        projected = history_content(raw, expanded, CFG)
        self.assertEqual(projected, "\n".join([*expanded, "END"]))
        self.assertEqual(output_lines(projected), expanded)
        self.assertEqual(output_lines("key 右\nkey 下\ntype 右"), ["key right", "key down", "type 右"])
        self.assertEqual(output_lines("done sample\nkey 左"), ["done sample", "key 左"])
        for line in ('type "key up+up"', "key ctrl+down+down", "key down+up", "key enter+enter", "key shift+tab"):
            self.assertEqual(output_lines(line), [line])
        self.assertEqual(output_lines("done 两行\nkey up+up"), ["done 两行", "key up+up"])
        self.assertEqual(output_lines("key Page+Down\nkey page up"), ["key pagedown", "key pageup"])
        self.assertEqual(output_lines('type "key Page+Down"'), ['type "key Page+Down"'])

    def test_explicit_buttons_must_preserve_the_button_and_target(self):
        self.assertEqual(read_action("click_xy 620 501 button=right", CFG),
                         {"op": "right_click", "ref": {"pixel": [620, 501]}})
        for line in ("click 2 button=other", "click 2 button=right left", "right_click 2 button=left",
                     "click 2 3 button=right", "click 2 BUTTON=other", "click 2 button = other",
                     "click_xy 4 2 button=right left", "click_xy 4 2 button=bogus", "right_click_xy 4 2 left"):
            with self.assertRaises(ValueError, msg=line):
                read_action(line, CFG)
        self.assertEqual(read_action('click "2 button=right"', CFG), {"op": "click", "ref": "2 button=right"})
        self.assertEqual(output_lines("click_xy 4 2 button=right END"), ["click_xy 4 2 button=right"])
        self.assertEqual(output_lines("click 2 button=right END"), ["click 2 button=right"])

    def test_answer_preview_only_streams_the_public_reply(self):
        for message, expected in (
            ("done Hello\n世界\nEND\nextra", "Hello\n世界"),
            ("fact HIGH private\ndone：Hello\n世界\nEND", "Hello\n世界"),
            ("done ENDing", "ENDing"),
            ("think ask", ""), ("click 7\ndone hidden", ""), ('type "done"', ""),
            ("fact secret\nclick 1", ""), ("fact secret\nkey ctrl+v", ""), ("doneish", ""),
        ):
            for chunks in ([message], list(message), *([message[:i], message[i:]] for i in range(len(message)))):
                with self.subTest(chunks=chunks):
                    preview = AnswerPreview()
                    self.assertEqual("".join(preview.feed(part) for part in chunks), expected)
        preview = AnswerPreview()
        self.assertEqual(preview.feed("do"), "")
        self.assertEqual(preview.feed("ne 开"), "开")
        self.assertEqual(preview.feed("始\nEN"), "始")
        self.assertEqual(preview.feed("D\n"), "")
        self.assertEqual(preview.feed("done private"), "")

    def test_duplicate_coordinate_wrapper_is_one_action_only_on_agreement(self):
        raw = (
            "click_xy 40 10<tool_call>\n<function=click_xy>\n<parameter=40, 10}\n"
            "</parameter>\n</function>\n</tool_call>"
        )
        self.assertEqual(output_lines("fact item\n" + raw), ["fact item", "click_xy 40 10"])
        for other in (raw[:-2], raw.replace(", 10", ", 15"), raw.replace("=click_", "=double_"), raw + "\nkey enter"):
            self.assertEqual(output_lines(other), other.splitlines())

    def test_one_text_parameter_or_literal_document(self):
        for name in ("type", "select"):
            document = '{"text":"a  b"}'
            for value in ("Sail", "  a  b\nkey enter ", document):
                envelope = json.dumps({"text": value})
                self.assertEqual(read_action(name + " " + envelope, CFG)["text"], value)
                self.assertEqual(read_action(name + " " + json.dumps(value), CFG)["text"], value)
            for invalid in ('{"text":"x","text":"y"}', '{"text":"x","more":2}', '{"text":1}'):
                with self.assertRaises(ValueError):
                    read_action(name + " " + invalid, CFG)

    def test_unambiguous_commands(self):
        for raw, expected in [
            ("fact：note\n" + CALL, ["fact note", "click_xy 40 10"]),
            ("```text\nkey END\nclick 1\n```", ["key END", "click 1"]),
            ('```\ntype "  note END  "\n```', ['type "  note END  "']),
            ("fact item\nclick_xy 1 7 END", ["fact item", "click_xy 1 7"]),
            ("wait 350 END", ["wait 350"]),
            ("click 2\nEND\nclick 1", ["click 2"]),
            ("click 2\n<tool_response>\nclick 1", ["click 2"]),
        ]:
            self.assertEqual(output_lines(raw), expected)

    def test_never_infer_a_command_or_change_text(self):
        for raw in (
            "key END",
            "key cmd+END",
            "click 26 END",
            "type bare END",
            'type "END"',
            'type "foo\u2028click 1"',
            'type "观察结果。<tool_call>"',
            "done abc END",
            "think more\nclick 1",
            "done abc\n" + CALL,
            "some prose\n" + CALL,
            CALL[:-3],
            CALL + "\n" + CALL,
            CALL.replace("click_xy 40 10", "key 组合键"),
            "```\nclick 1\nmore prose\n```",
            "```\nclick 1",
            "fact 说明" + CALL,
            "click 2\nclick_xy 1 2 END\nclick 3",
            "wait 1\nunknown\nclick 1",
        ):
            self.assertEqual(output_lines(raw), raw.split("\n"), raw)

    def test_dsml_uses_the_existing_decoder_without_coercing_labels(self):
        value = "  a \n\n  b  "
        text = dsml("type", "text", value)
        raw = "fact note\n" + text
        self.assertEqual(read_action(output_lines(raw)[1], CFG)["text"], value)
        tag = dsml("click", "ref", "85")
        self.assertEqual(read_action(output_lines(tag)[0], CFG)["ref"], "85")
        call = dsml("click_xy", "x", "7").replace(
            "</｜｜DSML｜｜ invoke>",
            '<｜｜DSML｜｜ parameter name="y">8</｜｜DSML｜｜ parameter>'
            '<｜｜DSML｜｜ parameter name="button">right</｜｜DSML｜｜ parameter></｜｜DSML｜｜ invoke>',
        )
        self.assertEqual(output_lines(call), ["right_click_xy 7 8"])
        with self.assertRaises(ValueError):
            read_action(output_lines(call.replace("right", "other"))[0], CFG)
        for bad in (text[:-3], tag + "\n" + tag, tag + "\nclick 2"):
            self.assertTrue(output_lines(bad)[0].startswith("<"))

    def test_named_calls_preserve_operands_and_canonicalize_history(self):
        cases = (
            ("click_xy", {"x": "2", "y": 3}, "click_xy 2 3"),
            ("click", {"y": 3, "x": 2}, "click_xy 2 3"),
            ("double", {"num": "7"}, "double 7"),
            ("right_click", {"target": "7"}, 'right_click "7"'),
            ("click", {"ref": 7, "button": "right"}, "right_click 7"),
            ("scroll", {"ref": 7, "direction": "down", "pages": 0.25}, "scroll 7 down pages=0.25"),
            ("scroll_xy", {"x": 2, "y": 3, "direction": "up"}, "scroll_xy 2 3 up"),
            ("drag", {"x1": 2, "y1": 3, "x2": 1, "y2": 9}, "drag 2 3 1 9"),
            ("replace", {"num": "7", "value": "  "}, 'replace 7 "  "'),
            ("select", {"text": "x"}, 'select "x"'),
            ("paste", {"text": "x\ny"}, 'paste "x\\ny"'),
            ("type", {"text": "  x "}, 'type "  x "'),
            ("key", {"keys": "cmd+a"}, "key cmd+a"),
            ("open", {"handle": "W5"}, "open W5"),
            ("open", {"app": "A B"}, 'open "A B"'),
            ("wait", {"ms": "50"}, "wait 50"),
            ("list_apps", {}, "list_apps"),
            ("list_windows", {"query": "Ab"}, 'list_windows "Ab"'),
        )
        for op, params, expected in cases:
            for raw in (json.dumps({"op": op, **params}), json.dumps({"name": op, "arguments": params})):
                with self.subTest(raw=raw):
                    lines = output_lines(raw)
                    self.assertEqual(read_action(lines[0], CFG), read_action(expected, CFG))
                    self.assertEqual(history_content(raw, lines, CFG), expected)
        for args in ({"x": 1}, {"x": 1, "y": 2, "num": 3}, {"x": 3, "y": True},
                     {"num": "1", "ref": 1}, {"num": "1 2"}, {"ref": 1, "extra": "x"}):
            with self.assertRaises(ValueError):
                read_action(json.dumps({"op": "click", **args}), CFG)
        with self.assertRaises(ValueError):
            read_action('{"op":"open","window":3}', CFG)


    def test_one_envelope_keeps_order_but_broken_markup_is_one_error(self):
        click = dsml("click", "num", "17")
        text = dsml("type", "text", "  a\nb  ")
        batch = (click + "\n" + text).replace("</｜｜DSML｜｜ calls>\n<｜｜DSML｜｜ calls>", "")
        self.assertEqual(output_lines(batch), ["click 17", 'type "  a\\nb  "'])
        broken = batch.replace("</｜｜DSML｜｜ invoke>", "", 1)
        self.assertEqual(output_lines(broken), [broken])
        with self.assertRaisesRegex(ValueError, "plain text"):
            read_action(broken, CFG)
        nested = {"name": "double_xy", "arguments": '{"x":2,"y":3}'}
        raw = json.dumps({"type": "function", "function": nested})
        self.assertEqual(history_content(raw, output_lines(raw), CFG), "double_xy 2 3")

    def test_receipt_boundary_only_ends_commands(self):
        for marker in ('实际回执：{}', 'user实际回执：{}', 'user\n实际回执：{}', '用户：继续', 'user: next'):
            with self.subTest(marker=marker):
                raw = "key a\n\n" + marker + "\nkey b"
                self.assertEqual(output_lines(raw), ["key a"])
                self.assertEqual(history_content(raw, output_lines(raw), CFG), "key a")
                self.assertEqual(output_lines(marker + "\nkey b"), [])
        for raw in ('type "user实际回执：{}"', "done 日志摘录\n实际回执：{}", "fact TITLE\ndone abc\n用户：xyz"):
            self.assertEqual(output_lines(raw), raw.splitlines())

    def test_projection_is_lossless_and_idempotent(self):
        def commands(body):
            return [read_action(s, CFG) for s in body if not s.startswith("fact ")]

        for raw, expected in [
            ("fact：note\n" + CALL, "fact note\nclick_xy 40 10"),
            ("fact note\nclick 2" + TAIL + "\nclick 1", "fact note\nclick 2"),
            ("wait 100 END", "wait 100"),
            ("click 1\nEND\nclick 2", "click 1"),
            ('type {"text":"a  b\\nclick 3"}\nEND', 'type "a  b\\nclick 3"\nEND'),
            ('select {"text":"Sail"}\nkey END', 'select "Sail"\nkey END'),
            ('open {"name":"TextEdit"}', 'open "TextEdit"'),
            (dsml("click", "ref", "85"), 'click "85"'),
            (dsml("type", "text", "  a \n\n  b  "), 'type "  a \\n\\n  b  "'),
        ]:
            with self.subTest(raw=raw):
                lines = output_lines(raw)
                copy = lines.copy()
                actual = history_content(raw, lines, CFG)
                self.assertEqual(actual, expected)
                self.assertEqual(lines, copy)
                self.assertEqual(history_content(actual, output_lines(actual), CFG), actual)
                self.assertEqual(commands(output_lines(actual)), commands(lines))

    def test_projection_leaves_literals_and_uncertain_batches_intact(self):
        for raw in (
            "",
            "fact alone",
            "think more\nclick 1",
            "done literal END\n" + CALL,
            "fact note  \n\nclick 2 \nEND\n",
            'type "foo\u2028click 1"',
            'type "END"',
            "click 26 END",
            "type bare END",
            "key END",
            CALL[:-3],
            CALL + "\nkey enter",
            'type "{\\"text\\":\\"x\\"}"',
            'type {"text":"a","text":"b"}',
            'type {"text":"valid"}\nunknown\nclick 1',
            'open {"app":"@window:4"}',
            "fact：note\nclick 2\nunknown",
            'type {"text": 1}',
        ):
            self.assertEqual(history_content(raw, output_lines(raw), CFG), raw)


def screen():
    return Image.new("RGB", SIZE)


class Timer(unittest.TestCase):
    def test_collapsing_menu_remains_a_menu_until_the_window_closes(self):
        def frame(tree):
            return SimpleNamespace(state=lambda: {"tree": tree})

        for ref in ("W1", "window=2"):
            self.assertTrue(has_menu(frame(f'Menu for {ref}: "" (modal unknown, parent=2, not expanded)')))
        self.assertTrue(has_menu(frame("4 button\n\t23 menu item")))
        self.assertFalse(has_menu(frame("2 text area Value: Menu for W1: example")))

    def test_scroll_requires_a_quiet_confirmed_frame(self):
        s = Stability(0, local=True)
        s.image(screen(), -1, -1)
        for n in range(1, 14):
            frame = screen()
            frame.paste("white", (40, 10 + n * 5, 240, 40 + n * 5))
            s.image(frame, n * 40, n * 40)
            self.assertIsNone(s.result(n * 40))
        quiet = n * 40 + QUIET
        s.image(frame, quiet - 1, quiet + 5)
        self.assertIsNone(s.result(quiet + 5))
        s.image(frame, quiet, quiet + 10)
        self.assertEqual(s.result(quiet + 10), "settled")

    def test_local_cursor_or_no_change_is_unknown(self):
        for width in (0, 2):
            s = Stability(0, local=True)
            im = screen()
            s.image(im, -1, -1)
            im.paste("white", (40, 40, 40 + width, 52))
            s.image(im, 50, 50)
            s.image(im, HISTORY, HISTORY)
            self.assertEqual(s.result(HISTORY), "unknown")

    def test_a_small_persistent_edit_releases_a_click_after_quiet(self):
        s = Stability(100)
        frame = screen()
        s.image(frame, 99, 99)
        frame.paste("white", (40, 40, 52, 52))
        s.image(frame, 110, 115)
        s.image(frame, 115 + QUIET - 1, 115 + QUIET - 1)
        self.assertIsNone(s.result(400))
        s.image(frame, 115 + QUIET, 400)
        self.assertEqual(s.result(400), "settled")

    def test_delay_without_visible_feedback_and_duplicate_frames(self):
        s = Stability(0)
        frame = screen()
        s.image(frame, -1, -1)
        s.image(frame, 600, 600)
        self.assertIsNone(s.result(600))
        frame.paste("white", (20, 20, 160, 160))
        s.image(frame, 700, 700)
        for confirmed in (690, 700):
            s.image(frame, confirmed, 890)
            self.assertIsNone(s.result(890))
        self.assertEqual(s.frames, 3)
        s.image(frame, TRANSITION, TRANSITION)
        self.assertEqual(s.result(TRANSITION), "settled")

    def test_video_without_and_with_a_new_stationary_region(self):
        s = Stability(0)
        s.image(screen(), -1, -1)
        for n in range(1, 24):
            frame = screen()
            if n % 2:
                frame.paste("white", (4, 12, 180, 140))
            if n >= 18:
                frame.paste("white", (300, 40, 360, 65))
            s.image(frame, n * 40, n * 40)
            if n * 40 < TRANSITION:
                self.assertIsNone(s.result(n * 40))
        self.assertEqual(s.result(920), "settled")
        frame.paste("white", (200, 40, 260, 75))
        s.image(frame, 960, 960)
        self.assertIsNone(s.result(970))

    def test_navigation_shell_can_pause_before_content_appears(self):
        s = Stability(0)
        s.image(screen(), -1, -1)
        frame = Image.new("RGB", SIZE, "white")
        s.image(frame, 50, 50)
        s.image(frame, 600, 600)
        self.assertIsNone(s.result(600))
        frame.paste("black", (10, 10, 90, 30))
        s.image(frame, TRANSITION - 10, TRANSITION - 10)
        self.assertIsNone(s.result(TRANSITION))
        self.assertEqual(s.result(LIMIT), "limit")

    def test_no_response_and_expired_confirmation(self):
        s = Stability(0)
        s.image(screen(), -1, -1)
        s.image(screen(), TRANSITION, TRANSITION)
        self.assertEqual(s.result(TRANSITION), "unknown")
        s = Stability(0)
        s.image(screen(), -1, -1)
        s.image(Image.new("RGB", SIZE, "white"), 80, 80)
        self.assertIsNone(s.result(UNCHANGED))
        self.assertEqual(s.result(LIMIT), "limit")


class WindowBindings(unittest.TestCase):
    def test_explicit_windows_foreground_window_scope_uses_same_model_handles(self):
        view = SimpleNamespace(window_refs=(5,))
        windows = Windows(count(1))
        for suffix in ("", " (window scope)"):
            state = {"app": "Notes", "tree": f'Window 5: "Two", App: "Notes"{suffix}; computer.app(7).read(window=5).'}
            self.assertEqual(windows.project(view, state)["tree"], 'Window W1: "Two", App: "Notes"')

    def test_reader_and_writer_keep_distinct_window_references(self):
        windows = Windows(count(1))
        state = {
            "app": "Editor",
            "tree": (
                'Windows in read scope, not expanded (1)\n\twindow=0 "Draft"\n'
                'Tree: full\nWindow 7: "Draft" (current); window=7\n'
                '15 text area Value: "window=7"\n\twindow=0 "literal"'
            ),
        }
        view = SimpleNamespace(window_refs=(0, 7), state=lambda: state)
        mapped = windows.project(view, state)
        self.assertIn('"Draft" → open W1', mapped["tree"])
        self.assertIn('Window W2: "Draft"', mapped["tree"])
        self.assertTrue(mapped["tree"].endswith('Value: "window=7"\n\twindow=0 "literal"'))
        rows = [{"appRef": "@app:2", "windows": [{"ref": "@window:0", "title": "Draft"}]}]
        result = windows.directory(rows, call=2)
        self.assertEqual(result[0]["windows"][0]["ref"], "W3")
        self.assertEqual(windows.resolve("W1", view), "open window=0")
        with self.assertRaises(UnknownWindow):
            windows.resolve("W3", view, call=2)
        self.assertEqual(windows.resolve("W3", view, call=3), 'open "@window:0"')
        view.window_refs = (7,)
        with self.assertRaises(UnknownWindow):
            windows.resolve("W1", view, call=3)
        self.assertEqual(rows[0]["windows"][0]["ref"], "@window:0")

    def test_scroll_distance_uses_frame_geometry_without_retargeting(self):
        image = SimpleNamespace(
            width=1600, height=900, source=(1920, 1080), anchor=None, frame=SimpleNamespace(origin=(0, 0), scale=(1, 1))
        )
        view = SimpleNamespace(window_bounds=(672, 198, 960, 614.4), image=image)
        self.assertEqual(bounds(view), [560, 165, 1359, 676])
        cmd = read_action("scroll_xy 1050 600 down", CFG)
        self.assertAlmostEqual(scroll_step(view, cmd)["pages"], 0.35 * 512 / 900)
        self.assertAlmostEqual(scroll_step(view, dict(cmd, direction="left"))["pages"], 0.175)
        self.assertEqual(scroll_step(view, dict(cmd, ref={"pixel": [1, 1]}))["pages"], 0.2)
        self.assertEqual(scroll_step(view, dict(cmd, pages=0.4))["pages"], 0.4)
        for suffix in ("0", "-.1", "1.1", "0.1 pages=0.2"):
            with self.assertRaises(ValueError):
                read_action("scroll_xy 40 10 left pages=" + suffix, CFG)


class DeviceLoop(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.port = Screen()
        self.trace = Trace(None, PROVIDERS["deepseek"])
        self.log = Journal()
        self.log.begin(self.trace)
        self.device = Device(self.port, self.log, threading.Event())
        await self.device.refresh()

    async def test_stop_on_browser_submission_prevents_dispatch_without_handoff(self):
        def stop(kind, **data):
            if kind == "submitted":
                self.device.cancelled.set()

        self.device.journal = Journal(stop)
        self.device.journal.begin(self.trace)
        self.device.web = SimpleNamespace(call=AsyncMock(return_value=({"status": "ok"}, "")))
        with self.assertRaises(asyncio.CancelledError):
            await self.device.execute("high", 1, self.device.current, ['browser_action {"kind":"snapshot"}'])
        self.device.web.call.assert_not_awaited()

    def receipts(self):
        return [event.value for event in self.log.events(self.log.cut) if event.kind == "receipt"]

    async def test_completed_normalization_keeps_original_request_and_decision_frame(self):
        raw = 'type {"text":"  abc  "}'
        await self.device.execute("fast", 2, self.device.current, [raw, 'replace 8 "hello"', 'select "hello"'])
        self.assertEqual(self.port.sent, ['type "  abc  "', 'replace 8 "hello"', 'select "hello"'])
        first = self.receipts()[0]
        self.assertEqual(first["command"]["text"], "  abc  ")
        self.assertEqual(first["request"], raw)
        self.assertEqual(first["frame"], 1)
        self.assertEqual(self.device.issued, 3)
        self.assertEqual(len(self.port.frames), 2)

    async def test_label_number_is_never_treated_as_element_id(self):
        with patch.object(type(self.device.current.view), "resolve_label", return_value=37) as resolve:
            await self.device.execute("fast", 2, self.device.current, ['click "85"'])
        resolve.assert_called_once_with("85")
        self.assertEqual(self.port.sent, ["click 37"])
        self.assertEqual(self.receipts()[0]["command"]["ref"], "85")
        self.assertEqual(self.receipts()[0]["command"]["resolved"], 37)

    async def test_unknown_handle_does_not_guess_or_send_the_tail(self):
        for index, line in enumerate(["open W9", "open window=9", 'open "@window:9"']):
            await self.device.execute("fast", index, self.device.current, [line, "key enter"])
            error, tail = self.receipts()[-2:]
            self.assertEqual((error["request"], error["code"], error["effect"]), (line, "unknown_reference", "none"))
            self.assertEqual(tail["status"], "not sent")
        self.assertFalse(self.port.sent)

    async def test_broad_native_change_returns_early_but_embedded_document_keeps_grace(self):
        async def frames(port, timer, clock):
            image = Image.new("RGB", SIZE, "white")
            # Anchor the quiet interval to the first frame, even with a fractional start.
            first = timer.start + 25
            for at in (first, first + QUIET, timer.start + TRANSITION):
                timer.image(image, at, at)
                if timer.result(at):
                    break

        for role, duration in (("window", 25 + QUIET), ("web area", TRANSITION)):
            self.port.tree = f"0 {role} Main\n2 button West"
            await self.device.refresh()
            before = len(self.port.frames)
            with patch("computer_use_agent.async_agent.wait.monitor", frames):
                await self.device.execute("fast", before, self.device.current, ["click 2", "wait"])
            timer = [e for e in self.trace.log["events"] if e["kind"] == "stability"][-1]
            self.assertAlmostEqual(timer["confirmed_ms"] - timer["anchor_ms"], duration)
            self.assertEqual(timer["reads"], 0)
            self.assertEqual(len(self.port.frames), before + 1)

    async def test_wait_only_samples_pixels_then_publishes_one_hybrid_frame(self):
        def latest():
            return SimpleNamespace(confirmed_at=time.time(), width=4, height=2, pixels=bytes(4 * 2 * 4))

        self.port.latest_image = latest
        await self.device.execute("fast", 2, self.device.current, ["scroll 2 down", "wait"])
        self.assertEqual(self.port.sent, ["scroll 2 down pages=0.2"])
        self.assertEqual(self.receipts()[-1]["result"], "settled")
        self.assertEqual(len(self.port.frames), 2)
        (stability,) = [e for e in self.trace.log["events"] if e["kind"] == "stability"]
        self.assertEqual(stability["reads"], 0)
        self.assertGreater(stability["frames"], 1)
        self.assertTrue(stability["local"])

    async def test_sdk_failure_keeps_trace_serializable_without_replaying_input(self):
        from computer_use.realtime_interface import Receipt

        for failure, expected in (
            (RuntimeError("private"), "RuntimeError"),
            ({"type": "timeout", "values": [True, 5, None, object()]},
             {"type": "timeout", "values": [True, 5, None, "object"]}),
            ({"code": "not_found", "attempts": [1]}, {"code": "not_found", "attempts": [1]}),
        ):
            with self.subTest(expected=expected):
                now = time.perf_counter_ns()
                frame = self.device.current
                reply = Receipt(
                    "click 1", frame.view.id, now, now, now, "error", "original error",
                    code="execution_failed", effect="partial", failure=failure,
                )
                with patch.object(self.port, "execute", return_value=reply) as send:
                    await self.device.execute("fast", 5, frame, [reply.request, "key enter"])
                send.assert_called_once()
                events = json.loads(json.dumps(self.trace.log["events"], allow_nan=False))
                self.assertEqual([e for e in events if e["kind"] == "sdk_error"][-1]["failure"], expected)
                error, tail = self.receipts()[-2:]
                self.assertEqual((error["reason"], tail["status"]), ("original error", "not sent"))

    async def test_legacy_and_incomplete_impacts_preserve_failure_and_do_not_replay(self):
        from computer_use.realtime_interface import Receipt

        actual = {
            "effects": [{"stage": "input", "state": "invoked", "transport": "clipboard"}],
            "clipboard_restoration": "restored",
        }
        invalid = dict(actual, clipboard_restoration=object())
        for i, impact in enumerate((
            {"attempts": [{"actual": actual}]}, {"attempts": [None]}, "invalid", {"attempts": [{"actual": invalid}]}
        )):
            with self.subTest(impact=impact):
                now = time.perf_counter_ns()
                frame = self.device.current
                reply = Receipt(
                    'type "X"', frame.view.id, now, now, now, "error", "original error",
                    code="execution_failed", effect="partial", impact=impact,
                )
                with patch.object(self.port, "execute", return_value=reply) as send:
                    await self.device.execute("fast", 5, frame, [reply.request, "key enter"])
                send.assert_called_once()
                error, tail = self.receipts()[-2:]
                self.assertEqual((error["code"], error["effect"], error["reason"]),
                                 ("execution_failed", "partial", "original error"))
                self.assertEqual(tail["status"], "not sent")
                self.assertEqual(self.device.issued, i + 1)
                self.assertIsNot(frame, self.device.current)
                if i == 0:
                    self.assertEqual(error["clipboard_restoration"], ["restored"])
                    self.assertEqual(error["input_transports"], ["clipboard"])
                else:
                    self.assertNotIn("input_transports", error)
                    self.assertEqual(self.trace.log["events"][-1]["kind"], "capture")
                    self.assertTrue(any(e["kind"] == "receipt_error" for e in self.trace.log["events"]))

    async def test_uncertain_effect_stays_in_the_receipt_without_replay(self):
        from computer_use.realtime_interface import Receipt

        stamp = time.perf_counter_ns()
        actual = SimpleNamespace(
            clipboard_restoration="restored",
            effects=[
                SimpleNamespace(transport="clipboard", stage="input", state="invoked"),
                SimpleNamespace(transport="globalHID", stage="input", state="possible"),
            ],
        )
        response = Receipt(
            'type "ABC"',
            self.device.current.view.id,
            stamp,
            stamp,
            stamp,
            "error",
            "no acknowledgement",
            code="execution_failed",
            effect="unknown",
            impact=SimpleNamespace(attempts=[SimpleNamespace(actual=actual)]),
        )
        with patch.object(self.port, "execute", return_value=response) as send:
            await self.device.execute("fast", 2, self.device.current, ['type "ABC"', "key enter"])
        send.assert_called_once()
        error, tail = self.receipts()
        self.assertEqual(error["clipboard_restoration"], ["restored"])
        self.assertEqual(error["input_transports"], ["clipboard"])
        self.assertEqual(error["effect"], "unknown")
        self.assertEqual(tail["status"], "not sent")
        self.assertEqual(self.device.issued, 1)
        self.assertEqual(len(self.port.frames), 2)
