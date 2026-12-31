"""Local contract tests. No live session, network, keyboard, or pointer."""

from __future__ import annotations

import json
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

from computer_use import ClickOption, Frame
from computer_use.realtime_interface import Action, Runtime, parse
from computer_use.realtime_interface.desktop import Screen
from computer_use.realtime_interface.protocol import lines
from PIL import Image

MODULE = "computer_use.realtime_interface"
SENT = SimpleNamespace(status="dispatched", detail="input accepted", impact="native progress")


def pixels(seq, *, origin=(-8.0, 10.0), confirmed=None):
    now = time.time()
    return Frame(
        str(seq),
        now,
        now if confirmed is None else confirmed,
        True,
        "desktop",
        0,
        0,
        8,
        4,
        origin,
        (2.0, 1.0),
        (),
        bytes([0, 0, 255, 255]) * 32,
    )


def connection():
    transport = SimpleNamespace()
    client = MagicMock(_controller=SimpleNamespace(transport=transport), _frame_display=MagicMock(return_value=None))
    client.transport = transport
    client.__enter__.return_value = client
    for method in ("click", "press_key", "paste", "type_text", "drag", "scroll"):
        getattr(client, method).return_value = SENT
    return client


@contextmanager
def rig(mode="hybrid", **options):
    def latest(**_options):
        return pixels(1)

    writer, reader, camera = connection(), connection(), connection()
    clients = [writer]
    if mode != "image":
        clients.append(reader)
    if sys.platform == "win32" and options.get("interval", 60) is None and mode == "hybrid":
        camera = writer
    elif mode != "ax":
        clients.append(camera)
    reader.list_apps.return_value = [SimpleNamespace(display_name="A", is_running=True, visible_window_count=1)]
    window = SimpleNamespace(app_is_foreground=True, app_id=7, window_ref=1, title="A")
    reader.list_windows.return_value.windows = (window,)
    reader.app.return_value.read.return_value.text = "Window 1\nTree: full\n0 button Test"
    camera.watch.return_value.latest.side_effect = latest
    options.setdefault("interval", 60)
    options.setdefault("action_gap", 0)
    with patch(MODULE + ".desktop.Computer", side_effect=clients) as factory:
        runtime = Runtime(mode, max_side=4, **options)
        yield runtime, writer, reader, camera
        if factory.call_count != len(clients):
            raise AssertionError(f"Expected {len(clients)} SDK connections, got {factory.call_count}")
        factory.assert_has_calls([call(allow_global_input=True, input_mode="foreground")] * len(clients))
        for client in clients:
            client.__exit__.assert_called_once()


class ProtocolTests(unittest.TestCase):
    @patch.object(sys, "platform", "win32")
    def test_windows_literal_drive_paths(self):
        for path in (r"D:\codes\async_cua_test.txt", r"C:\Users\Test A\新建 文档.txt", r"E:\tools\log.txt"):
            for verb in ("type", "paste", "replace 17"):
                with self.subTest(verb=verb, path=path):
                    self.assertEqual(parse(f'{verb} "{path}"'), parse(verb + " " + json.dumps(path)))
        # Valid JSON, including intentional escapes, retains its original meaning.
        self.assertEqual(parse(r'type "a:\nline two"').text, "a:\nline two")
        self.assertEqual(parse(r'type C:\temp\new.txt').text, r"C:\temp\new.txt")
        self.assertEqual(parse(r'type "D:\\codes\\file.txt"').text, r"D:\codes\file.txt")
        for bad in (r'type "x\codes"', r'type "D:\codes" key enter', r'type "D:\\codes\other"', r'type "D:\codes'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse(bad)

    @patch.object(sys, "platform", "darwin")
    def test_other_platforms_still_require_json_escapes(self):
        with self.assertRaises(ValueError):
            parse(r'type "D:\codes\file.txt"')

    def test_default_page_count_is_float(self):
        self.assertIsInstance(Action("scroll", direction="down").pages, float)
        self.assertEqual(parse("scroll down"), Action("scroll", direction="down"))

    def test_text_deltas_and_data(self):
        self.assertEqual(
            list(lines(["ty", 'pe "A\\nB"\r', "\nkey enter\n\nke", "y tab"])), ['type "A\\nB"', "key enter", "key tab"]
        )
        self.assertEqual(parse('type " A\\nB "').text, " A\nB ")
        self.assertEqual(parse("type 北京 站").text, "北京 站")
        self.assertEqual(parse("key cmd + a").text, "cmd+a")
        self.assertEqual(parse("click 0").ref, 0)
        self.assertEqual(parse("click_xy 1 2"), parse("click 1 2"))
        self.assertEqual(parse("scroll 0 left pages=0.5").pages, 0.5)
        self.assertEqual(parse("scroll down 3").pages, 3)
        self.assertEqual(parse("drag 0 1 2 3").end, (2, 3))

    def test_malformed_is_not_an_action(self):
        for line in (
            "",
            "think",
            "click_xy 12",
            "click 1 2 3",
            "key X\nkey Y",
            'type "truncated',
            "scroll down nan",
            "scroll -1 down",
            "drag 1 2",
            "click 2.0",
        ):
            with self.subTest(line=line), self.assertRaises(ValueError):
                parse(line)


class DesktopTests(unittest.TestCase):
    def test_old_ax_session_survives_foreground_switch(self):
        with rig("ax", interval=0.01) as (rt, _, reader, _):
            first, second = MagicMock(), MagicMock()
            first.read.return_value.text = "0 button A"
            second.read.return_value.text = "0 button B"
            reader.app.side_effect = [first] + [second] * 100
            with rt:
                old = rt.observe(timeout=2)
                self.assertEqual(rt.observe(after=old, timeout=2).text, "0 button B")
                receipt = rt.execute("double 0", frame=old)
                self.assertTrue(receipt.ok)
                first.read.return_value.read_details.assert_called_once_with(element=0, length=1)
                first.element.assert_called_once_with(0)
                second.element.assert_not_called()
                reader.click.assert_called_once_with(ClickOption(count=2), target=first.element.return_value)
                self.assertEqual(receipt.frame_id, old.id)

    def test_missing_reference_does_not_use_later_frame(self):
        with rig("ax") as (rt, _, reader, _), rt:
            old = rt.observe(timeout=2)
            reader.app.return_value.read.return_value.read_details.side_effect = ValueError("Absent from original")
            r = rt.execute("click 99", frame=old)
            self.assertEqual((r.dispatch_ns, r.effect, r.detail), (None, "none", "Absent from original"))
            reader.app.return_value.element.assert_not_called()
            reader.click.assert_not_called()

    def test_image_binding_and_coordinates(self):
        with rig("image", interval=0.01) as (rt, writer, _, camera):
            camera.watch.return_value.latest.side_effect = [pixels(1)] + [pixels(2, origin=(50, 100))] * 100
            with rt:
                old = rt.observe(timeout=2)
                self.assertEqual(Image.open(BytesIO(old.image.jpeg)).size, (4, 2))
                self.assertEqual(old.image.frame.pixels, b"")
                self.assertEqual(rt.observe(after=old, timeout=2).image.frame.origin, (50, 100))
                results = rt.execute_stream(["right_click 3 1\nscroll down 3\ndrag 0 0 3 1\nclick 4 0"], frame=old)
                writer.click.assert_called_once_with(ClickOption(button="right"), at=(-5.0, 12.0))
                writer.scroll.assert_called_once_with("down", at=(-6.0, 12.0), pages=3)
                writer.drag.assert_called_once_with((-8.0, 10.0), (-5.0, 12.0))
                self.assertIn("outside", results[-1].detail)
                self.assertIsNone(results[-1].dispatch_ns)

    def test_hybrid_reports_missing_channel_instead_of_delivering_a_partial_frame(self):
        for channel in ("AX", "image"):
            with self.subTest(channel=channel), rig() as (rt, writer, reader, camera):
                op = reader.list_apps if channel == "AX" else camera.watch
                op.side_effect = RuntimeError(channel + " unavailable")
                with rt, self.assertRaisesRegex(RuntimeError, channel + " unavailable"):
                    rt.observe(timeout=2)
                self.assertEqual(rt.frames_since(), ())
                writer.click.assert_not_called()

    def test_confirmation_advances_on_unchanged_pixels(self):
        camera = connection()
        slot = pixels(2, confirmed=20)
        camera.watch.return_value.latest.side_effect = [slot, slot, replace(slot, confirmed_at=24)]
        screen = Screen(camera, 4)
        old = screen.read(20)
        new = screen.read(23)
        self.assertIs(new.jpeg, old.jpeg)
        self.assertEqual(new.frame.confirmed_at, 24)
        screen.close()

    def test_stalled_ring_is_reopened_once_and_stale_frame_is_not_returned(self):
        camera = connection()
        camera.watch.return_value.latest.return_value = pixels(2, confirmed=10)
        screen = Screen(camera, 4)
        with self.assertRaisesRegex(RuntimeError, "confirmed"):
            screen.read(20)
        self.assertEqual(camera.watch.call_count, 2)
        self.assertIsNone(screen.stream)


class RuntimeTests(unittest.TestCase):
    def test_pointer_has_one_turn_owner_and_no_camera_owner(self):
        for platform in ("darwin", "win32"):
            with patch.object(sys, "platform", platform), rig(task_pointer=True) as (rt, writer, reader, camera), rt:
                self.assertEqual(reader.transport.pointer_mode, "task")
                self.assertEqual(writer.transport.pointer_mode, "follow")
                self.assertNotIn("pointer_mode", vars(camera.transport))
        with rig() as (rt, writer, reader, _), rt:
            for client in (writer, reader):
                self.assertNotIn("pointer_mode", vars(client.transport))

    @patch.object(sys, "platform", "win32")
    def test_windows_path_reaches_writer_once(self):
        with rig() as (rt, writer, _, _), rt:
            frame = rt.observe(timeout=2)
            typed, saved = rt.execute_batch([r'type "D:\codes\async_cua_test.txt"', "key enter"], frame=frame)
            self.assertTrue(typed.ok and saved.ok)
            writer.type_text.assert_called_once_with(r"D:\codes\async_cua_test.txt")
            writer.paste.assert_not_called()
            writer.press_key.assert_called_once_with("enter")

    def test_equal_clock_ticks_do_not_make_a_cached_sample_new(self):
        with (
            patch("time.monotonic_ns", return_value=1),
            patch("time.perf_counter_ns", return_value=1),
            rig("ax", interval=None) as (rt, _, reader, _),
            rt,
        ):
            first = rt.observe(timeout=2)
            second = rt.observe(after=first, timeout=2)
            self.assertGreater(second.id, first.id)
            receipt = rt.execute("key enter", frame=second)
            reader.app.return_value.read.return_value.text = "After"
            third = rt.observe(after=receipt, timeout=2)
            self.assertEqual(third.text, "After")
            self.assertIs(rt.observe(timeout=0), third)

    def test_dispatch_and_trace_share_the_performance_clock(self):
        with patch("time.monotonic_ns", return_value=1), rig("ax", interval=None) as (rt, _, _, _), rt:
            zero = time.perf_counter_ns()
            frame = rt.observe(timeout=2)
            receipt = rt.execute("key enter", frame=frame)
            self.assertGreaterEqual(frame.started_ns, zero)
            self.assertGreaterEqual(receipt.dispatch_ns, frame.finished_ns)
            self.assertLessEqual(receipt.finished_ns, time.perf_counter_ns())

    def test_sampling_and_action_intervals(self):
        for value in (0, -1, float("nan"), float("inf")):
            with self.subTest(interval=value), self.assertRaisesRegex(ValueError, "interval"):
                Runtime(interval=value)
        for value in (-1, float("nan"), float("inf")):
            with self.subTest(action_gap=value), self.assertRaisesRegex(ValueError, "gap"):
                Runtime(action_gap=value)

    def test_observe_rejects_foreign_frames_and_receipts(self):
        with rig("ax") as (source, _, _, _), source:
            frame = source.observe(timeout=2)
            receipt = source.execute("key a", frame=frame)
        with rig("ax") as (other, _, _, _), other:
            for reference in (frame, receipt):
                with self.assertRaisesRegex(ValueError, "another runtime"):
                    other.observe(after=reference, timeout=0)

    def test_stream_starts_before_next_delta_and_keeps_one_decision_frame(self):
        with rig(action_gap=0.01) as (rt, writer, _, _), rt:
            obs = rt.observe(timeout=2)

            def chunks():
                yield "ty"
                writer.type_text.assert_not_called()
                yield "pe 北京站\nke"
                writer.type_text.assert_called_once_with("北京站")
                yield 'y enter\ntype "one\\nkey tab"'

            receipts = rt.execute_stream(chunks(), frame=obs)
            self.assertEqual([r.frame_id for r in receipts], [obs.id] * 3)
            writer.press_key.assert_called_once_with("enter")
            writer.paste.assert_called_once_with("one\nkey tab")
            self.assertGreaterEqual(receipts[1].dispatch_ns - receipts[0].finished_ns, 9_000_000)
            newer = rt.observe(after=receipts[-1], timeout=2)
            self.assertGreaterEqual(newer.started_ns, receipts[-1].finished_ns)
            self.assertEqual([e.receipt for e in rt.events_since() if e.kind == "receipt"], list(receipts))

    @patch.object(sys, "platform", "darwin")
    def test_global_keyboard_waits_for_click_focus_only(self):
        with rig("image") as (rt, _, _, _), rt:
            frame = rt.observe(timeout=2)
            first, second = rt.execute_batch(["click_xy 1 1", "click_xy 2 1"], frame=frame)
            self.assertTrue(first.ok and second.ok)
            self.assertLess(second.dispatch_ns - first.finished_ns, 150_000_000)
            for line in ('type "日本語"', 'paste "hello"', "key enter"):
                before, after = rt.execute_batch(["click_xy 1 1", line], frame=frame)
                self.assertTrue(after.ok)
                self.assertGreaterEqual(after.dispatch_ns - before.finished_ns, 199_000_000)

    def test_complete_command_batch_and_open_receipt(self):
        with rig("image") as (rt, writer, _, _), rt:
            frame = rt.observe(timeout=2)
            writer.app.return_value.read.return_value.preparation = {"foreground": True}
            results = rt.execute_batch(['open "Example App"', 'type "keep spaces  "', "key tab"], frame=frame)
            self.assertEqual([r.status for r in results], ["requested", "dispatched", "dispatched"])
            writer.app.assert_called_once_with("Example App")
            writer.paste.assert_called_once_with("keep spaces  ")
            self.assertEqual(results[1].feedback["text_channel"], "paste")
            with self.assertRaises(TypeError):
                rt.execute_batch("key a", frame=frame)
            self.assertEqual(rt.execute_stream([], frame=frame), ())

    def test_failure_exposes_partial_effect_and_no_replay(self):
        with rig("ax") as (rt, writer, _, _), rt:
            error = RuntimeError("lost connection")
            error.effect, error.code, error.impact = "partial", "transport", "3 events"
            writer.press_key.side_effect = error
            frame = rt.observe(timeout=2)
            first, failed = rt.execute_stream(["type a\nkey enter\nkey tab\n"], frame=frame)
            self.assertEqual((first.status, first.impact), ("dispatched", "native progress"))
            self.assertEqual(
                (failed.code, failed.detail, failed.effect, failed.impact),
                ("transport", "lost connection", "partial", "3 events"),
            )
            self.assertEqual(failed.request, "key enter")
            self.assertEqual(failed.failure["type"], "RuntimeError")
            self.assertTrue(failed.failure["frames"])
            self.assertNotIn("lost connection", str(failed.failure))
            writer.press_key.assert_called_once_with("enter")
            self.assertGreater(rt.observe(timeout=2).id, frame.id)

    def test_source_failure_does_not_send_partial_tail(self):
        def broken():
            yield "key a\ntype some"
            raise ConnectionError("stream lost")

        with rig("ax") as (rt, writer, _, _), rt:
            with self.assertRaises(ConnectionError):
                rt.execute_stream(broken(), frame=rt.observe(timeout=2))
            writer.press_key.assert_called_once_with("a")
            writer.type_text.assert_not_called()
            self.assertEqual([e.request for e in rt.events_since() if e.receipt], ["key a"])

    def test_crossed_capture_cannot_be_used_as_feedback(self):
        entered, release = threading.Event(), threading.Event()
        with rig("ax", interval=0.01) as (rt, _, reader, _):
            n = 0

            def capture(**kwargs):
                nonlocal n
                n += 1
                if n == 2:
                    entered.set()
                    release.wait(2)
                return SimpleNamespace(text=str(n))

            reader.app.return_value.read.side_effect = capture
            with rt:
                old = rt.observe(timeout=2)
                self.assertTrue(entered.wait(2))
                r = rt.execute("key tab", frame=old)
                release.set()
                new = rt.observe(after=r, timeout=2)
                self.assertGreaterEqual(int(new.text), 3)
                self.assertIn("crossed", [e.kind for e in rt.events_since()])

    def test_batches_do_not_interleave(self):
        entered, release = threading.Event(), threading.Event()
        with rig("ax", interval=0.01) as (rt, writer, _, _), rt, ThreadPoolExecutor(2) as pool:
            frame = rt.observe(timeout=2)

            def batch():
                yield "key a\n"
                entered.set()
                release.wait(2)
                yield "key b"

            left = pool.submit(rt.execute_stream, batch(), frame=frame)
            self.assertTrue(entered.wait(2))
            right = pool.submit(rt.execute, "key c", frame=frame)
            self.assertGreater(rt.observe(after=frame, timeout=2).id, frame.id)
            release.set()
            self.assertTrue(right.result(timeout=2).ok)
            self.assertEqual(len(left.result(timeout=2)), 2)
            self.assertEqual(writer.press_key.call_args_list, [call("a"), call("b"), call("c")])

    def test_observation_history_does_not_replace_decision_binding(self):
        with rig("ax", frame_history=2) as (rt, _, reader, _), rt:
            original = rt.observe(timeout=2)
            a = rt.execute("key a", frame=original)
            middle = rt.observe(after=a, timeout=2)
            b = rt.execute("key b", frame=middle)
            latest = rt.observe(after=b, timeout=2)
            self.assertEqual(rt.frames_since(), (middle, latest))
            self.assertEqual(rt.frames_since(middle.id), (latest,))
            self.assertEqual(rt.execute("click 0", frame=original).frame_id, original.id)
            reader.click.assert_called_once()

    def test_capture_error_is_not_silently_replaced_by_old_state(self):
        with rig("ax") as (rt, _, reader, _), rt:
            first = rt.observe(timeout=2)
            reader.list_windows.side_effect = RuntimeError("unavailable")
            r = rt.execute("key a", frame=first)
            with self.assertRaisesRegex(RuntimeError, "unavailable") as caught:
                rt.observe(after=r, timeout=2)
            self.assertIs(caught.exception.__cause__, reader.list_windows.side_effect)
            self.assertEqual(rt.events_since()[-1].kind, "capture_error")

    def test_close_wakes_waiter_without_waiting_for_network(self):
        with rig("ax") as (rt, writer, _, _), rt, ThreadPoolExecutor(2) as pool:
            first = rt.observe(timeout=2)
            started, resume = threading.Event(), threading.Event()

            def source():
                yield "key a\n"
                started.set()
                resume.wait(2)
                yield "key b\n"

            sending = pool.submit(rt.execute_stream, source(), frame=first)
            self.assertTrue(started.wait(2))
            frame = rt.observe(timeout=2)
            waiter = pool.submit(rt.observe, after=frame, timeout=3)
            rt.close()
            resume.set()
            with self.assertRaises(RuntimeError):
                waiter.result(timeout=1)
            with self.assertRaises(RuntimeError):
                sending.result(timeout=1)
            writer.press_key.assert_called_once_with("a")

    def test_ownership_history_and_timeout(self):
        with rig("ax", history=3) as (rt, _, _, _), rt:
            frame = rt.observe(timeout=2)
            with self.assertRaises(TimeoutError):
                rt.observe(after=frame, timeout=0)
            with self.assertRaises(ValueError):
                rt.execute("key a", frame=replace(frame, _owner=object()))
            r = rt.execute("key a", frame=frame)
            rt.observe(after=r, timeout=2)
            events = rt.events_since()
            self.assertEqual(len(events), 3)
            self.assertEqual(rt.events_since(events[-2].seq), (events[-1],))
        with self.assertRaises(RuntimeError):
            rt.execute("key b", frame=frame)


def captured(text, role="button", native=12, *, screenshot=None, member=True, space="macos:screen"):
    windows = [{"ref": 3, "native_window": 12, "current": True, "title": "Draft"}]
    meta = {"application": "A", "windows": windows, "input_state": "member" if member else "other"}

    def details(*, element=None, length):
        if element is None:
            data = "Captured interface metadata: " + json.dumps(meta)
        else:
            source = json.dumps({"scope": ["app", 7, native]})
            box = json.dumps({"space": space, "x": -7, "y": 11, "width": 2, "height": 2})
            data = f'Details\nSource: {source}\n\t"role": "{role}"\n\t"geometry.bounds": {box}\n'
        return SimpleNamespace(text=data, next=None)

    return SimpleNamespace(text=text, read_details=details, screenshot=screenshot)


class HybridTests(unittest.TestCase):
    def test_desktop_pixel_poll_preserves_decision_frame_and_skips_ax(self):
        with rig(interval=None, thumbnail_size=(3, 2)) as (rt, _, reader, camera), rt:
            obs = rt.observe(timeout=2)
            self.assertEqual(rt.scope, "desktop")
            self.assertEqual(obs.image.thumbnail_rgb, bytes([255, 0, 0]) * 6)
            self.assertFalse(obs.image.frame.pixels)
            stream = camera.watch.return_value
            stream.latest.side_effect = [
                replace(pixels(1, confirmed=time.time() - 1), confirmed_monotonic_ns=10),
                pixels(2),
            ]
            stream.checkpoint.return_value = 20
            self.assertEqual(rt.latest_image().frame_id, "2")
            stream.latest.assert_called_with(confirmed_after=20, timeout=0.25)
            self.assertEqual(rt.frames_since(), (obs,))
            reader.app.return_value.read.assert_called_once()

    def test_implicit_activations_choose_one_transport_and_explicit_mouse_stays_mouse(self):
        for role, pointer_first in (("button", True), ("link", True), ("popup_button", False), ("menu_item", False)):
            with self.subTest(role=role), rig(interval=None, activate_controls=True) as (rt, _, reader, _), rt:
                app = reader.app.return_value
                app.read.return_value = captured("1 control", role, native=25 if role == "menu_item" else 12)
                element = app.element.return_value
                sent = SimpleNamespace(stage="input", state="invoked", mechanism="AXPress")
                attempt = SimpleNamespace(actual=SimpleNamespace(effects=[sent]))
                element.activate.return_value = SimpleNamespace(
                    status="dispatched", detail="", impact=SimpleNamespace(attempts=[attempt])
                )
                obs = rt.observe(timeout=2)
                receipt = rt.execute("click 1", frame=obs)
                self.assertTrue(receipt.ok)
                self.assertTrue(receipt.feedback["semantic"])
                element.activate.assert_called_once_with(observe=False, pointer_first=pointer_first)
                element.activate.side_effect = ValueError("unknown result")
                failed = rt.execute("click 1", frame=obs)
                self.assertFalse(failed.ok)
                self.assertIsNone(failed.feedback["semantic"])
                reader.click.assert_not_called()
                self.assertTrue(rt.execute("click 1 left", frame=obs).ok)
                reader.click.assert_called_once_with(ClickOption(), target=element)
                self.assertEqual(element.activate.call_count, 2)

    def test_replace_and_fractional_scroll_use_original_element(self):
        with rig(interval=None) as (rt, writer, reader, _), rt:
            app = reader.app.return_value
            app.read.return_value = captured("1 text field", "text_field")
            element = app.element.return_value
            element.type_text.return_value = SENT
            obs = rt.observe(timeout=2)
            for value in ("", "  Hello  "):
                self.assertTrue(rt.execute("replace 1 " + json.dumps(value), frame=obs).ok)
                element.type_text.assert_called_with(value, replace=True)
            writer.type_text.assert_not_called()
            self.assertTrue(rt.execute("scroll 1 down pages=2e-2", frame=obs).ok)
            reader.scroll.assert_called_once_with("down", target=element, pages=.02)
            for bad in ('replace 0 "abc"', "replace 1 7", 'select ""', 'select "x" "y"'):
                self.assertIsNone(rt.execute(bad, frame=obs).dispatch_ns)

    def test_original_window_and_label_bindings_are_verified_against_the_decision_capture(self):
        with rig(interval=None) as (rt, _, reader, _), rt:
            app = reader.app.return_value
            tree = 'Window 3: "Draft"; window=3\nTree: full\n1 window Draft\n2 button 85 | 3 button Try'
            cap = captured(tree)
            read = cap.read_details

            def details(*, element=None, length):
                page = read(element=element, length=length)
                if element == 1:
                    page.text = page.text.replace('"button"', '"window"')
                elif element in (2, 3):
                    page.text += '\t"name": ' + json.dumps("85" if element == 2 else "Try")
                return page

            cap.read_details = details
            app.read.return_value = cap
            obs = rt.observe(timeout=2)
            self.assertEqual(obs.window_refs, (3,))
            self.assertEqual(obs.window_bounds, (-7, 11, 2, 2))
            self.assertEqual(obs.resolve_label("85"), 2)
            target = rt.execute("click 2", frame=obs).feedback["target"]
            self.assertEqual(target, {"role": "button", "label": ("85",)})
            with self.assertRaises(ValueError):
                obs.resolve_label("8")
            app.read.assert_called_once()

    def test_select_only_unique_visible_focused_literal_and_report_verified_selection(self):
        value = "👋X\nABC👋"
        tree = "Row 1: Column 2: 3 text area (reports focus) Value: " + json.dumps(value)
        records = [
            "Source: " + json.dumps({"session": 1, "node": 42}),
            '\t"role": "text_area"',
            '\t"states.focused": true',
            '\t"control_value.value": ' + json.dumps(value),
            '\t"text.unit": "utf16_code_unit"',
            '\t"text.selections": [{"start":2,"end":5}]',
        ]
        with rig(interval=None) as (rt, _, reader, _), rt:
            app = reader.app.return_value
            cap = app.read.return_value
            cap.text = tree
            page = SimpleNamespace(text="\n".join(records), next=None)
            cap.read_details.return_value = page
            element = app.element.return_value
            element.select_text.return_value = SENT
            current = element.read.return_value
            current.text = "Element 3: text area"
            current.read_details.return_value = page
            obs = rt.observe(timeout=2)
            self.assertEqual(obs.state()["文本位置"]["已选原文"], "X\nA")
            self.assertTrue(rt.execute(r'select "X\nA"', frame=obs).ok)
            element.select_text.assert_called_once_with("X\nA", expected_value=value, observe=False)
            for literal in ("👋", "missing"):
                self.assertIsNone(rt.execute("select " + json.dumps(literal), frame=obs).dispatch_ns)
            app.read.return_value = SimpleNamespace(
                text='3 text area (reports focus) Value: "👋…" ', read_details=cap.read_details
            )
            partial = rt.observe(after=obs, timeout=2)
            self.assertNotIn("已选原文", partial.state()["文本位置"])
            self.assertIsNone(rt.execute('select "ABC"', frame=partial).dispatch_ns)
            self.assertEqual(element.select_text.call_count, 1)

    def test_incomplete_actions_do_not_truncate_a_verified_text_value(self):
        from computer_use.realtime_interface.evidence import _focused_value

        fields = {"role": "text_field", "control_value.value": "record.txt", "states.focused": True}
        tree = "24 text field (reports focus) Value: record.txt, Action list: incomplete"
        self.assertEqual(_focused_value(tree, 24, fields), "record.txt")
        self.assertIsNone(_focused_value(tree, 24, fields | {"control_value.value": "record"}))
        self.assertIsNone(_focused_value(tree + " more", 24, fields))

    def test_windows_rebuilt_tree_encodes_once_without_a_cache_candidate(self):
        with patch(MODULE + ".desktop.sys.platform", "win32"), rig(interval=None) as (rt, _, reader, camera), rt:
            reader.app.return_value.read.return_value = captured("A")
            first = rt.observe(timeout=2)
            latest = camera.watch.return_value.latest
            latest.reset_mock()
            rt.observe(after=first, timeout=2)
            self.assertEqual(latest.call_count, 1)

    def test_windows_post_input_recheck_keeps_latest_bindings_for_identical_text(self):
        with patch(MODULE + ".desktop.sys.platform", "win32"), rig(interval=None) as (rt, _, reader, camera), rt:
            newest = captured("A", native=25)
            read = reader.app.return_value.read
            updated = threading.Event()

            def sample(**_kwargs):
                if read.call_count == 3:
                    updated.set()
                    return newest
                return captured("A")

            def current_frame(**_kwargs):
                return pixels(3 if updated.is_set() else 2)

            read.side_effect = sample
            first = rt.observe(timeout=2)
            receipt = rt.execute("key enter", frame=first)
            camera.watch.return_value.latest.side_effect = current_frame
            second = rt.observe(after=receipt, timeout=2)
            self.assertEqual(read.call_count, 3)
            self.assertIs(second._capture, newest)  # pylint: disable=protected-access
            self.assertEqual(second.image.frame.frame_id, "3")

    def test_windows_encodes_during_render_only_after_live_uia_reply(self):
        from computer_use.interaction.read.acquisition.facts import tree_cache

        with patch(MODULE + ".desktop.sys.platform", "win32"), rig(interval=None) as (rt, _, reader, camera), rt:
            live = threading.Event()
            encoded = threading.Event()
            reader.app.return_value.read.return_value = captured("A")
            first = rt.observe(timeout=2)
            camera.watch.return_value.latest.reset_mock()

            def read(**_kwargs):
                live.set()
                scope = SimpleNamespace(request=SimpleNamespace(scope_kind="window"))
                profile = SimpleNamespace(scope=scope, options={"visible_only": True})
                tree_cache.record_batch(None, SimpleNamespace(profile=profile, reply=None))
                self.assertTrue(encoded.wait(1))
                return captured("A")

            def frame(**_kwargs):
                self.assertTrue(live.is_set())
                image = pixels(7)
                encoded.set()
                return image

            reader.app.return_value.read.side_effect = read
            camera.watch.return_value.latest.side_effect = frame
            second = rt.observe(after=first, timeout=2)
            self.assertEqual(second.image.frame.frame_id, "7")
            self.assertEqual(camera.watch.return_value.latest.call_count, 1)

            def another_batch(**kwargs):
                result = read(**kwargs)
                tree_cache.record_batch(None, SimpleNamespace(profile=SimpleNamespace(
                    scope=SimpleNamespace(request=SimpleNamespace(scope_kind="element"))
                )))
                return result

            def batch_frame(**kwargs):
                return pixels(8) if encoded.is_set() else frame(**kwargs)

            # A later acquisition makes that early frame insufficient,
            # even if both renderings have the same text.
            encoded.clear()
            reader.app.return_value.read.side_effect = another_batch
            camera.watch.return_value.latest.side_effect = batch_frame
            self.assertEqual(rt.observe(after=second, timeout=2).image.frame.frame_id, "8")

    @patch(MODULE + ".desktop.tree_cache.desktop_candidate", lambda _: True)
    def test_windows_discards_speculative_image_after_same_text_full_walk(self):
        with patch(MODULE + ".desktop.sys.platform", "win32"), rig(interval=None) as (rt, _, reader, camera), rt:
            # A provider can move controls without changing the printable text.
            reader.app.return_value.read.return_value = captured("A")
            first = rt.observe(timeout=2)
            older = [pixels(10)]

            def next_frame(**_kwargs):
                return older.pop() if older else pixels(11)

            camera.watch.return_value.latest.side_effect = next_frame
            second = rt.observe(after=first, timeout=2)
            self.assertEqual(second.image.frame.frame_id, "11")

    @patch(MODULE + ".desktop.tree_cache.desktop_candidate", lambda _: True)
    def test_windows_reconfirms_same_text_after_a_foreground_change(self):
        from computer_use.interaction.read.acquisition.facts import tree_cache

        with patch(MODULE + ".desktop.sys.platform", "win32"), rig(interval=None) as (rt, _, reader, camera), rt:
            epochs = []

            def same_text(**_kwargs):
                epochs.append(tree_cache.desktop_epoch())
                return captured("A")

            read = reader.app.return_value.read
            read.side_effect = same_text
            window, = reader.list_windows.return_value.windows
            window.window_ref, window.title = 4, "first"
            first = rt.observe(timeout=2)
            second = rt.observe(after=first, timeout=2)
            self.assertIsNotNone(epochs[0])
            self.assertIs(epochs[0], epochs[1])
            for name, value in (("window_ref", 5), ("title", "second")):
                with self.subTest(name=name):
                    setattr(window, name, value)
                    frames = iter((pixels(10), None))

                    def next_frame(it=frames, **_kwargs):
                        return next(it) or pixels(11)

                    camera.watch.return_value.latest.side_effect = next_frame
                    second = rt.observe(after=second, timeout=2)
                    self.assertEqual(second.image.frame.frame_id, "11")
                    self.assertIsNot(epochs[-1], epochs[-2])

    @patch(MODULE + ".desktop.tree_cache.desktop_candidate", lambda _: True)
    def test_windows_overlaps_an_idle_pair_and_reconfirms_a_changed_tree(self):
        with patch(MODULE + ".desktop.sys.platform", "win32"), rig(interval=None) as (rt, _, reader, camera), rt:
            read = reader.app.return_value.read
            read.return_value = captured("A")
            first = rt.observe(timeout=2)
            started = threading.Event()
            older = pixels(10)

            def change(**_kwargs):
                self.assertTrue(started.wait(1))
                return captured("B")

            def frame(**_kwargs):
                if not started.is_set():
                    started.set()
                    return older
                return pixels(11)

            read.side_effect = change
            camera.watch.return_value.latest.side_effect = frame
            second = rt.observe(after=first, timeout=2)
            self.assertEqual(second.state()["tree"], "B")
            self.assertEqual(second.image.frame.frame_id, "11")

    @staticmethod
    def test_windows_active_hwnd_overrides_first_sibling():
        from computer_use.identity import FrozenRecord
        from computer_use.session.window_catalogue import retain_foreground_window

        with rig(interval=None) as (rt, _, reader, _), rt:
            windows = [
                FrozenRecord({"app_is_foreground": True, "app_id": 7, "window_ref": i, "title": "A"})
                for i in (3, 6)
            ]
            retain_foreground_window(windows[1])
            reader.list_windows.return_value.windows = windows
            rt.observe(timeout=2)
            reader.app.return_value.read.assert_called_once_with(
                window=6, view="tree", full=True, visual="never", allow_foreground=False
            )

    def test_windows_checkbox_and_menu_use_bound_mouse_click_and_pixel_feedback(self):
        for role in ("checkbox", "menu_item"):
            with self.subTest(role=role), rig(interval=None) as (rt, _, reader, _), rt:
                app = reader.app.return_value
                app.read.return_value = captured("1 control", role, space="windows:screen")
                result = rt.execute("click 1", frame=rt.observe(timeout=2))
                app.element.return_value.perform_action.assert_not_called()
                reader.click.assert_called_once_with(ClickOption(), target=app.element.return_value)
                self.assertEqual(result.feedback["image_xy"], [2, 1])

    @patch.object(sys, "platform", "win32")
    def test_windows_right_click_preserves_button_and_receiver(self):
        with rig(interval=None, activate_controls=True) as (rt, writer, reader, _), rt:
            app = reader.app.return_value
            app.read.return_value = captured("Window 1\nTree: full\n1 button", space="windows:screen")
            frame = rt.observe(timeout=2)
            self.assertTrue(rt.execute("right_click 1", frame=frame).ok)
            reader.click.assert_called_once_with(ClickOption(button="right"), target=app.element.return_value)
            app.element.return_value.perform_action.assert_not_called()
            app.element.return_value.activate.assert_not_called()
            writer.click.assert_not_called()
            frame = rt.observe(after=frame, timeout=2)
            self.assertTrue(rt.execute("right_click_xy 2 1", frame=frame).ok)
            writer.click.assert_called_once_with(ClickOption(button="right"), at=(-6.0, 12.0))
            self.assertEqual(reader.click.call_count, 1)

    def test_explicit_active_window_header_keeps_its_observation_reference(self):
        from computer_use.realtime_interface.evidence import published_windows

        windows = [{"ref": 5, "title": "Two", "in_scope": True}]
        text = 'Window 5: "Two", App: "Notes" (window scope); computer.app(7).read(window=5).'
        self.assertEqual(published_windows(text, windows), (5,))
        self.assertEqual(published_windows(text.replace("Two", "One"), windows), ())

    def test_changes_compare_only_with_an_unambiguous_decision_tree(self):
        header = "Window 1\nTree: full\n"
        rows = [f"{n} button Item number {n}" for n in range(24)]
        with rig(interval=None, prefer_diff=True) as (rt, _, reader, _), rt:
            def sample(buttons, previous=None):
                reader.app.return_value.read.return_value = captured(header + "\n".join(buttons))
                return rt.observe(after=previous, timeout=2)

            old = sample(rows)
            intermediate = sample([*rows, "40 button temporary"], old)
            changed = sample([*rows[:-1], "23 button Confirm"], intermediate)
            body = changed.state(after=old)["tree"]
            self.assertIn("Tree: patch", body)
            self.assertIn("23 button Confirm", body)
            self.assertNotIn("40", body)
            self.assertIn("Tree: full", changed.state()["tree"])
            for other in (
                replace(old, _owner=object()),
                replace(old, id=changed.id),
                replace(old, _app=MagicMock()),
                replace(old, _native="different"),
                replace(old, _windows=(99,)),
            ):
                self.assertEqual(changed.state(after=other), changed.state())
            current = changed
            for prefix in ([*rows[:-1], "Focus changed"], [*rows[:-1], "2 button Duplicate"], reversed(rows[:-1])):
                current = sample([*prefix, "23 button Confirm"], current)
                self.assertEqual(current.state(after=old), current.state())

    def test_single_window_header_and_directory_do_not_render_all_captured_details(self):
        from computer_use.interaction.read.presentation.content import DisplayText, text
        from computer_use.interaction.read.presentation.document import DisplayDocument
        from computer_use.interaction.read.presentation.headers import InterfaceHeader, MemberHeading
        from computer_use.session.observation import LazyObservation

        member = MemberHeading(3, "Draft", "w", False, True, False, None, "none", False, True, True)
        header = InterfaceHeader("Editor", "application", None, 3, None, "unknown", (member,), (),
                                 {"platform": "windows", "application": "editor"}, 7)
        doc = DisplayDocument((DisplayText("interface_header", (header,)), text("\nTree: full\n0 window Draft")))
        with rig(interval=None) as (rt, _, reader, _), rt:
            reader.app.return_value.read.return_value = LazyObservation(doc)
            with patch.object(LazyObservation, "read_details", side_effect=AssertionError("rendered diagnostics")):
                frame = rt.observe(timeout=2)
            self.assertEqual(frame.state()["title"], "Draft")
            self.assertEqual(frame.resolve_window(3, "Editor"), 3)
            with self.assertRaises(ValueError):
                frame.resolve_window(7, "Editor")

    def test_desktop_fallback_keeps_screenshot_but_never_reuses_old_refs(self):
        with rig(interval=None, allow_image_fallback=True) as (rt, writer, reader, _), rt:
            first = rt.observe(timeout=2)
            reader.app.return_value.read.return_value = captured("Window 1\nTree: unavailable")
            frame = rt.observe(after=first, timeout=2)
            self.assertTrue(frame.issues)
            self.assertTrue(frame.image.jpeg)
            self.assertFalse(rt.execute("click 0", frame=frame).ok)
            self.assertTrue(rt.execute("click_xy 1 1", frame=frame).ok)
            reader.click.assert_not_called()
            writer.click.assert_called_once()

    def test_demand_pair_rechecks_ax_and_discards_crossed_tree(self):
        with rig(interval=None) as (rt, writer, reader, _):
            read = reader.app.return_value.read
            read.side_effect = [captured("A"), captured("A"), captured("B")]
            with rt:
                first = rt.observe(timeout=2)
                self.assertEqual(first.state()["tree"], "A")
                receipt = rt.execute("key enter", frame=first)
                self.assertEqual(read.call_count, 1)
                second = rt.observe(after=receipt, timeout=2)
                self.assertEqual(read.call_count, 3)
                self.assertEqual(second.state()["tree"], "B")
                self.assertIsNotNone(second.image)
                self.assertGreaterEqual(second.started_ns, receipt.finished_ns)
                self.assertEqual(writer.press_key.call_count, 1)

    def test_axpress_binds_original_checkbox_and_inline_menu_only(self):
        for role, native, semantic in (
            ("check_box", 12, True),
            ("menu_item", 12, True),
            ("menu_item", 25, False),
            ("button", 12, False),
        ):
            with self.subTest(role=role, native=native), rig(interval=None) as (rt, writer, reader, _):
                app = reader.app.return_value
                app.read.return_value = captured("1 control", role, native)
                element = app.element.return_value
                element.perform_action.return_value = SENT
                with rt:
                    frame = rt.observe(timeout=2)
                    result = rt.execute("click 1", frame=frame)
                    self.assertTrue(result.ok, result)
                    self.assertEqual(result.feedback["image_xy"], [2, 1])
                    if semantic:
                        element.perform_action.assert_called_once_with("AXPress")
                        reader.click.assert_not_called()
                    else:
                        element.perform_action.assert_not_called()
                        reader.click.assert_called_once()
                    mouse = rt.execute("click 1 left", frame=frame)
                    self.assertTrue(mouse.ok)
                    self.assertEqual(element.perform_action.call_count, int(semantic))
                    self.assertIs(reader.click.call_args.kwargs["target"], element)
                    writer.click.assert_not_called()

    def test_failed_press_is_not_a_pointer_retry(self):
        with rig(interval=None) as (rt, _, reader, _):
            app = reader.app.return_value
            app.read.return_value = captured("1 checkbox", "check_box")
            app.element.return_value.perform_action.side_effect = RuntimeError("uncertain")
            with rt:
                r = rt.execute("click 1", frame=rt.observe(timeout=2))
                self.assertEqual((r.effect, r.status), ("unknown", "error"))
                reader.click.assert_not_called()

    def test_namespaces_have_distinct_connections(self):
        with rig(interval=None) as (rt, writer, reader, _):
            app = SimpleNamespace(
                display_name="A", id=72, is_running=True, aliases=(), identifier="A.id", visible_window_count=1
            )
            writer.list_apps.return_value = [app]
            writer.list_windows.return_value = SimpleNamespace(
                windows=[SimpleNamespace(app_id=72, window_ref=3, title="Elsewhere")], stop_reasons=()
            )
            writer.show_window.return_value = SimpleNamespace(status="dispatched", observation_status="available")
            reader.app.return_value.read.return_value = captured('Window 3: "Draft"; window=3\nTree: full\n1 button')
            reader.show_window.return_value = SENT
            with rt:
                frame = rt.observe(timeout=2)
                unknown = rt.execute('open "@window:3"', frame=frame)
                self.assertEqual((unknown.code, unknown.effect), ("unknown_reference", "none"))
                self.assertTrue(rt.execute("open window=3", frame=frame).ok)
                reader.show_window.assert_called_once_with(window=3)
                writer.show_window.assert_not_called()
                rows = rt.execute("list_windows", frame=frame)
                self.assertIsNone(rows.dispatch_ns)
                self.assertEqual(rows.feedback["result"][0]["windows"][0]["title"], "Elsewhere")
                self.assertTrue(rt.execute('open "@window:3"', frame=frame).ok)
                writer.show_window.assert_called_once_with(window=3)

    def test_same_name_catalogue_queries_once_and_keeps_window_owners(self):
        with rig(interval=None) as (rt, writer, _, _), rt:
            writer.list_apps.return_value = [
                SimpleNamespace(
                    display_name="A", id=i, identifier=str(i), aliases=(), is_running=True, visible_window_count=1
                )
                for i in (4, 8)
            ]
            writer.list_windows.return_value = SimpleNamespace(
                windows=[SimpleNamespace(app_id=i, window_ref=i, title=str(i)) for i in (8, 4, 2)], stop_reasons=()
            )
            receipt = rt.execute("list_windows", frame=rt.observe(timeout=2))
            self.assertTrue(receipt.ok, receipt)
            writer.list_windows.assert_called_once_with(app_name="A")
            rows = receipt.feedback["result"]
            self.assertEqual(
                [r["windows"] for r in rows],
                [
                    [{"ref": "@window:4", "title": "4"}],
                    [{"ref": "@window:8", "title": "8"}],
                ],
            )

    def test_scoped_window_uses_one_capture_and_directed_keyboard(self):
        writer, reader = connection(), connection()
        window = SimpleNamespace(title="Draft", app_id=7, window_ref=3, app_is_foreground=True)
        reader.list_windows.return_value.windows = (window,)
        reader.show_window.return_value = SENT
        buffer = BytesIO()
        Image.new("RGB", (80, 60)).save(buffer, "PNG")
        app = reader.app.return_value
        app.read.return_value = captured("Other title\nTree: full\n1 button", screenshot=buffer.getvalue())
        app.press_key.return_value = SENT
        with (
            patch(MODULE + ".desktop.Computer", side_effect=[writer, reader]),
            Runtime(app="A", title="Draft", max_side=40, interval=None, action_gap=0) as rt,
        ):
            obs = rt.observe(timeout=2)
            self.assertNotIn("Other title", obs.text)
            self.assertTrue(rt.execute("key command+comma", frame=obs).ok)
            app.press_key.assert_called_once_with("cmd+,", window=3)
            writer.press_key.assert_not_called()
            self.assertTrue(rt.execute("double_xy 10 10", frame=obs).ok)
            app.point.return_value.at.assert_called_once_with((20, 20))
            self.assertIs(reader.click.call_args.kwargs["target"], app.point.return_value.at.return_value)
            app.read.assert_called_once_with(window=3, view="both", full=True, visual="never", allow_foreground=False)
            self.assertEqual(rt.scope, "window")
            self.assertEqual(rt.latest_image().source, (80, 60))
            app.read.assert_called_with(window=3, view="image", full=True, visual="never", allow_foreground=False)
            reader.show_window.assert_called_once_with(window=3)
            self.assertTrue(rt.execute("focus_window", frame=obs).ok)
            self.assertEqual(reader.show_window.call_args_list, [call(window=3), call(window=3)])
            self.assertEqual(rt.frames_since(), (obs,))
            self.assertFalse(rt.execute("open B", frame=obs).ok)
            self.assertFalse(rt.execute("list_windows", frame=obs).ok)

    def test_cancel_before_send(self):
        with rig(interval=None) as (rt, writer, _, _), rt:
            cancel = threading.Event()
            cancel.set()
            result = rt.execute("key enter", frame=rt.observe(timeout=2), cancel=cancel)
            self.assertEqual((result.status, result.dispatch_ns, result.effect), ("error", None, "none"))
            writer.press_key.assert_not_called()

    def test_argument_normalization(self):
        self.assertEqual(parse('open {"app":"Editor"}'), parse('open "Editor"'))
        self.assertEqual(parse("open “Editor”").alternate, "Editor")
        self.assertEqual(parse("key command + grave").text, "cmd+\x60")
        self.assertEqual(parse("scroll 2 down pages=0.5").pages, 0.5)
        self.assertEqual(parse("scroll target=2 direction=up").ref, 2)
        for raw in [
            'open {"app":"A","app":"B"}',
            'open {"name":"@window:2"}',
            "open window=-2",
            "click_xy 1",
            "click 1 left left",
        ]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse(raw)

    def test_optional_selection_requires_same_source_and_utf16_value(self):
        from computer_use.realtime_interface.evidence import selection

        def details(node):
            records = [
                "Source: " + json.dumps({"session": 1, "node": node}),
                '\t"role": "text_area"',
                '\t"states.focused": true',
                '\t"control_value.value": ' + json.dumps("👋X\nA"),
                '\t"text.unit": "utf16_code_unit"',
                '\t"text.selections": [{"start":2,"end":5}]',
            ]
            return SimpleNamespace(text="\n".join(records), next=None)

        app = MagicMock()
        cap = MagicMock(text="3 text area (reports focus)")
        cap.read_details.return_value = details(42)
        now = app.element.return_value.read.return_value
        now.text = "Element 3: text area"
        now.read_details.return_value = details(42)
        self.assertEqual(selection(cap, app), {"编号": 3, "选区[行,列]，终点不含": [[1, 2], [2, 2]]})
        now.read_details.return_value = details(43)
        self.assertIsNone(selection(cap, app))

    def test_unavailable_secondary_surface_keeps_the_live_tree(self):
        text = (
            "Window 3\nTree: full\nAX: collected; Image: not requested.\n0 button West\n"
            "Menu source 9\nAX: unavailable; Image: not requested.\ntree: stale_target"
        )
        with rig(interval=None) as (rt, _, reader, _), rt:
            reader.app.return_value.read.return_value = captured(text)
            frame = rt.observe(timeout=2)
            self.assertEqual(frame.state()["tree"], text)
            self.assertTrue(frame.image.jpeg)
            self.assertTrue(rt.execute("click 0", frame=frame).ok)
            reader.click.assert_called_once()
            reader.app.return_value.read.assert_called_once()

    def test_sdk_unavailable_caption_is_not_a_tree(self):
        with rig(interval=None) as (rt, _, reader, _):
            reader.app.return_value.read.return_value = captured("Window 1\nTree: unavailable")
            with rt, self.assertRaisesRegex(RuntimeError, "Missing AX tree"):
                rt.observe(timeout=2)
            self.assertFalse(rt.frames_since())

    def test_open_running_app_by_alias_selects_only_exact_window(self):
        with rig(interval=None) as (rt, writer, _, _):
            app = SimpleNamespace(
                display_name="Alpha", id=9, identifier="a", aliases=["Editor"], is_running=True, visible_window_count=1
            )
            writer.list_apps.return_value = [app]
            writer.list_windows.return_value = SimpleNamespace(
                windows=[SimpleNamespace(app_id=9, window_ref=12)], stop_reasons=()
            )
            writer.show_window.return_value = SimpleNamespace(status="verified", observation_status="available")
            with rt:
                result = rt.execute('open "Editor"', frame=rt.observe(timeout=2))
                self.assertTrue(result.ok, result)
                writer.show_window.assert_called_once_with(window=12)
                writer.app.assert_not_called()

    def test_read_only_diffs_are_never_based_on_unpublished_background_samples(self):
        with self.assertRaisesRegex(ValueError, "on-demand"):
            Runtime(prefer_diff=True)
        with rig(interval=None, prefer_diff=True) as (rt, _, reader, _), rt:
            rt.observe(timeout=2)
            reader.app.return_value.read.assert_called_once_with(
                view="tree", full=False, visual="never", allow_foreground=False
            )
